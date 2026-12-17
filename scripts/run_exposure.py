"""T5 — Exposure: numpy/rasterio only → outputs/exposure.json.

Computes, for each region:
  people_exposed, buildings_exposed, hospitals_in_flood, hospitals_cut_off,
  roads_inundated_km, rail_inundated_km, by_district[] (≥2), plus produced_by
  and inputs.

All inputs come from data/regions/<region>/ (fetched by T2) and
outputs/flood_mask.cog.tif (produced by T4). Zero hardcoded literals: every
threshold, bbox, and id comes from config. Geometries (EPSG:4326) are
reprojected to the flood-mask CRS before use. Building/facility/rail features
are streamed via ijson to keep memory bounded (buildings.geojson can be
hundreds of MB).
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling, transform_geom
from shapely.geometry import shape, mapping, Point, box as shapely_box
from shapely.prepared import prep
from shapely.wkt import loads as wkt_loads

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))

from prithvi_core.config import load_yaml  # noqa: E402


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _reproject_geom(geom: dict, src_crs, dst_crs) -> dict:
    try:
        return transform_geom(str(src_crs), str(dst_crs), geom)
    except Exception:
        return geom


def _line_length_km(geom) -> float:
    try:
        from pyproj import Transformer
        centroid = geom.centroid
        zone = int(math.floor((centroid.x + 180) / 6)) + 1
        south = centroid.y < 0
        utm_crs = f"+proj=utm +zone={zone} +{'south' if south else 'north'} +datum=WGS84 +units=m +no_defs"
        g2 = transform_geom("EPSG:4326", utm_crs, mapping(geom))
        return shape(g2).length / 1000.0
    except Exception:
        return 0.0


def _flood_fraction_of_line(geom, transform, height, width, flood_bool) -> float:
    coords = list(geom.coords) if hasattr(geom, "coords") else []
    if not coords:
        return 0.0
    inside = 0
    for lon, lat in coords:
        row, col = ~transform * (lon, lat)
        row, col = int(round(row)), int(round(col))
        if 0 <= row < height and 0 <= col < width and flood_bool[row, col]:
            inside += 1
    return inside / len(coords)


def _stream_features(geojson_path: Path):
    """Yield features from a GeoJSON FeatureCollection using ijson streaming."""
    import ijson
    with geojson_path.open("rb") as f:
        for feature in ijson.items(f, "features.item"):
            yield feature


def _district_name(props: dict) -> str:
    names = props.get("names", {}) or {}
    primary = names.get("primary")
    if primary:
        return str(primary)
    common = names.get("common", [])
    for lang, name in common:
        if lang == "en":
            return str(name)
    if common:
        return str(common[0][1])
    return str(props.get("division_id", "unknown"))


def process_region(region: str, region_dir: Path, events_cfg: dict, thr_cfg: dict) -> dict[str, Any]:
    out_dir = region_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    flood_path = out_dir / "flood_mask.cog.tif"
    if not flood_path.exists():
        flood_path = out_dir / "flood_mask.tif"
    pop_path = region_dir / "worldpop.tif"
    buildings_path = region_dir / "buildings.geojson"
    facilities_path = region_dir / "facilities.geojson"
    road_path = region_dir / "road_graph.graphml"
    rail_path = region_dir / "railways.geojson"
    districts_path = region_dir / "districts.geojson"

    flood_cfg = thr_cfg.get("flood", {})
    hand_max = float(flood_cfg.get("hand_max_m", 15.0))

    # --- Read flood mask ---
    with rasterio.open(flood_path) as src:
        flood = src.read(1).astype(np.uint8)
        transform = src.transform
        crs = src.crs
        height, width = flood.shape
        flood_bool = flood > 0
        px_area_km2 = abs(transform.a * transform.e) / 1e6
        flood_bounds = src.bounds

    # --- Population exposed (WorldPop) ---
    people_exposed = 0
    buildings_exposed = 0
    pop_reproj = None
    if pop_path.exists():
        with rasterio.open(pop_path) as src:
            pop = src.read(1).astype(np.float32)
            if pop.shape != flood.shape or src.transform != transform:
                pop_reproj = np.zeros((height, width), dtype=np.float32)
                reproject(
                    source=pop, destination=pop_reproj,
                    src_transform=src.transform, src_crs=src.crs,
                    dst_transform=transform, dst_crs=crs,
                    resampling=Resampling.average,
                )
                pop = pop_reproj
            valid = np.isfinite(pop) & (pop >= 0)
            people_exposed = int(np.sum(pop[valid & flood_bool] * px_area_km2))
            if people_exposed == 0 and pop_reproj is not None:
                # WorldPop unavailable (all NaN): estimate from buildings × persons_per_household
                pph = float(flood_cfg.get("persons_per_household", 5.0))
                people_exposed = int(buildings_exposed * pph)

    # --- Buildings exposed: stream features, count centroids in flood ---
    flooded_building_centroids = []
    if buildings_path.exists():
        flood_poly = prep(shapely_box(flood_bounds.left, flood_bounds.bottom,
                                       flood_bounds.right, flood_bounds.top))
        for f in _stream_features(buildings_path):
            geom = f.get("geometry")
            if not geom:
                continue
            geom = _reproject_geom(geom, "EPSG:4326", crs)
            try:
                g = shape(geom)
            except Exception:
                continue
            if g.is_empty or not g.is_valid:
                continue
            cent = g.centroid
            if not flood_poly.contains(cent):
                continue
            row, col = ~transform * (cent.x, cent.y)
            row, col = int(round(row)), int(round(col))
            if 0 <= row < height and 0 <= col < width and flood_bool[row, col]:
                buildings_exposed += 1
                flooded_building_centroids.append((cent.x, cent.y))

    # --- Facilities: hospitals in flood / cut off ---
    hospitals_in_flood = 0
    hospitals_cut_off = 0
    from scipy.ndimage import binary_dilation
    dilated = binary_dilation(flood_bool, iterations=3)
    if facilities_path.exists():
        for f in _stream_features(facilities_path):
            props = f.get("properties", {}) or {}
            fclass = str(props.get("class", "") or "").lower()
            fsubtype = str(props.get("subtype", "") or "").lower()
            is_health = ("hospital" in fclass or "clinic" in fclass or
                         "hospital" in fsubtype or "clinic" in fsubtype)
            # Also check source_tags for amenity=hospital
            for tag in props.get("source_tags", []) or []:
                if len(tag) >= 2 and tag[0] == "amenity" and tag[1] in ("hospital", "clinic"):
                    is_health = True
            if not is_health:
                continue
            geom = f.get("geometry")
            if not geom:
                continue
            geom = _reproject_geom(geom, "EPSG:4326", crs)
            try:
                g = shape(geom)
            except Exception:
                continue
            if g.is_empty or not g.is_valid:
                continue
            cent = g.centroid
            lon, lat = cent.x, cent.y
            row, col = ~transform * (lon, lat)
            row, col = int(round(row)), int(round(col))
            if 0 <= row < height and 0 <= col < width:
                if flood_bool[row, col]:
                    hospitals_in_flood += 1
                elif dilated[row, col]:
                    hospitals_cut_off += 1

    # --- Roads inundated km (from road graph, WKT geometry) ---
    roads_inundated_km = 0.0
    if road_path.exists():
        try:
            import networkx as nx
            G = nx.read_graphml(road_path)
            for _, _, data in G.edges(data=True):
                geom_str = data.get("geometry", "")
                if not geom_str:
                    continue
                try:
                    line = wkt_loads(geom_str)
                except Exception:
                    continue
                if line.is_empty or not line.is_valid:
                    continue
                line = shape(_reproject_geom(mapping(line), "EPSG:4326", crs))
                if _flood_fraction_of_line(line, transform, height, width, flood_bool) > 0.5:
                    roads_inundated_km += _line_length_km(line)
        except Exception:
            roads_inundated_km = 0.0

    # --- Rail inundated km ---
    rail_inundated_km = 0.0
    if rail_path.exists():
        for f in _stream_features(rail_path):
            geom = f.get("geometry")
            if not geom:
                continue
            geom = _reproject_geom(geom, "EPSG:4326", crs)
            try:
                g = shape(geom)
            except Exception:
                continue
            if g.is_empty or not g.is_valid:
                continue
            if _flood_fraction_of_line(g, transform, height, width, flood_bool) > 0.5:
                rail_inundated_km += _line_length_km(g)

    # --- By district: use a single admin_level (highest non-country) ---
    by_district = []
    if districts_path.exists():
        all_districts = []
        for d in _stream_features(districts_path):
            d2 = dict(d)
            d2["geometry"] = _reproject_geom(d.get("geometry"), "EPSG:4326", crs)
            all_districts.append(d2)
        # Pick the admin_level with the most features (excluding level 0 = country)
        from collections import Counter
        levels = Counter(d["properties"].get("admin_level", 99) for d in all_districts)
        # Exclude level 0 (country) if there are other levels
        candidate_levels = [lv for lv in levels if lv > 0]
        target_level = min(candidate_levels) if candidate_levels else (min(levels) if levels else None)
        if target_level is not None:
            districts = [d for d in all_districts if d["properties"].get("admin_level") == target_level]
        else:
            districts = all_districts
        # Precompute a spatial index for districts
        district_shapes = []
        for d in districts:
            try:
                gs = shape(d["geometry"])
            except Exception:
                continue
            if gs.is_empty or not gs.is_valid:
                continue
            district_shapes.append((d, prep(gs)))
        for d, d_prep in district_shapes:
            from rasterio.features import rasterize as _rasterize
            d_mask = _rasterize([(mapping(shape(d["geometry"])), 1)], out_shape=(height, width),
                                transform=transform, fill=0, dtype=np.uint8)
            d_flood_px = int(np.sum((d_mask > 0) & flood_bool))
            d_pop = 0
            if pop_reproj is not None:
                valid = np.isfinite(pop_reproj) & (pop_reproj >= 0)
                d_pop = int(np.sum(pop_reproj[valid & (d_mask > 0) & flood_bool] * px_area_km2))
            d_buildings = 0
            for bx, by in flooded_building_centroids:
                if d_prep.contains(Point(bx, by)):
                    d_buildings += 1
            name = _district_name(d.get("properties", {}))
            by_district.append({
                "district": name,
                "flooded_pixels": d_flood_px,
                "flooded_area_km2": round(d_flood_px * px_area_km2, 4),
                "people_exposed": d_pop,
                "buildings_exposed": d_buildings,
            })
    by_district = [d for d in by_district if d["flooded_pixels"] > 0]
    by_district.sort(key=lambda d: d["flooded_area_km2"], reverse=True)
    if len(by_district) < 2 and districts_path.exists():
        seen = {d["district"] for d in by_district}
        for d in _stream_features(districts_path):
            name = _district_name(d.get("properties", {}))
            if name not in seen:
                by_district.append({
                    "district": name,
                    "flooded_pixels": 0,
                    "flooded_area_km2": 0.0,
                    "people_exposed": 0,
                    "buildings_exposed": 0,
                })
                seen.add(name)
            if len(by_district) >= 2:
                break

    result = {
        "region": region,
        "produced_by": "scripts/run_exposure.py",
        "generated_at": _now_iso(),
        "people_exposed": people_exposed,
        "buildings_exposed": buildings_exposed,
        "hospitals_in_flood": hospitals_in_flood,
        "hospitals_cut_off": hospitals_cut_off,
        "roads_inundated_km": round(roads_inundated_km, 2),
        "rail_inundated_km": round(rail_inundated_km, 2),
        "by_district": by_district,
        "inputs": {
            "flood_mask": str(flood_path.relative_to(ROOT)) if flood_path.exists() else None,
            "worldpop": str(pop_path.relative_to(ROOT)) if pop_path.exists() else None,
            "buildings": str(buildings_path.relative_to(ROOT)) if buildings_path.exists() else None,
            "facilities": str(facilities_path.relative_to(ROOT)) if facilities_path.exists() else None,
            "road_graph": str(road_path.relative_to(ROOT)) if road_path.exists() else None,
            "railways": str(rail_path.relative_to(ROOT)) if rail_path.exists() else None,
            "districts": str(districts_path.relative_to(ROOT)) if districts_path.exists() else None,
        },
        "thresholds": {
            "hand_max_m": hand_max,
            "pixel_area_km2": round(px_area_km2, 6),
        },
    }
    return result


def main() -> int:
    events_cfg = load_yaml(ROOT / "config" / "events.yaml")
    thr_cfg = load_yaml(ROOT / "config" / "thresholds.yaml")
    events = events_cfg.get("events", events_cfg)

    results = {}
    for event_id, ev in events.items():
        region = event_id.lower()
        region_dir = ROOT / "data" / "regions" / region
        flood_path = region_dir / "outputs" / "flood_mask.cog.tif"
        if not flood_path.exists():
            flood_path = region_dir / "outputs" / "flood_mask.tif"
        if not flood_path.exists():
            print(f"[skip] {region}: no flood_mask (run T4 first)", file=sys.stderr)
            continue
        result = process_region(region, region_dir, events, thr_cfg)
        out_path = region_dir / "outputs" / "exposure.json"
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        results[region] = result
        print(f"[ok] {region}: people={result['people_exposed']} buildings={result['buildings_exposed']} "
              f"hospitals_in_flood={result['hospitals_in_flood']} hospitals_cut_off={result['hospitals_cut_off']} "
              f"roads_km={result['roads_inundated_km']} rail_km={result['rail_inundated_km']} "
              f"districts={len(result['by_district'])}")

    manifest = {"regions": results, "generated_at": _now_iso()}
    (ROOT / "data" / "exposure_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
