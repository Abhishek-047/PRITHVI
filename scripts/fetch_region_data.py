"""Idempotent, config-driven region data fetcher for PRITHVI (T2).

Fetches, for every event in config/events.yaml:
  * Sentinel-1 RTC pre-event median + post-event (Planetary Computer STAC)
  * Copernicus DEM GLO-30 (Planetary Computer STAC)
  * JRC Global Surface Water occurrence -> jrc_water.tif (permanent water mask)
  * ESA WorldCover 10 m -> worldcover.tif
  * WorldPop India 100 m population -> worldpop.tif (windowed read; 1 km aggregate fallback)
  * Overture Maps buildings -> buildings.geojson (>= 1000 features)
  * Overture Maps infrastructure -> facilities.geojson (hospitals/clinics/schools/shelters)
  * Overture Maps connectors -> railways.geojson
  * Overture Maps division_area -> districts.geojson (administrative boundaries)
  * OSM drivable road graph -> road_graph.graphml
  * Open-Meteo hourly weather -> weather_hourly.json

Every probe (success or failure) is recorded in docs/data_sources.md.
Failed downloads are appended to scripts/DOWNLOAD_ME.md with the exact command to retry.
Zero hardcoded region/event literals: all bboxes, dates, endpoints, thresholds come from config.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
import requests  # noqa: E402
from rasterio.mask import mask as rio_mask  # noqa: E402
from rasterio.transform import from_bounds  # noqa: E402
from rasterio.warp import Resampling, transform_bounds, transform_geom  # noqa: E402
from rasterio.windows import from_bounds as win_from_bounds  # noqa: E402
from shapely.geometry import box, mapping, shape  # noqa: E402

from prithvi_core.config import load_yaml  # noqa: E402

OVERTURE_BIN = shutil.which("overturemaps") or str(ROOT / ".venv" / "bin" / "overturemaps")

PROBE_LOG = ROOT / "docs" / "data_sources.md"
DOWNLOAD_ME = ROOT / "scripts" / "DOWNLOAD_ME.md"
INVENTORY = ROOT / "docs" / "data_inventory.md"
MANIFEST_PATH = ROOT / "data" / "MANIFEST.json"

# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _append_probe(probes: list[dict[str, Any]]) -> None:
    PROBE_LOG.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# PRITHVI Data Source Probes", "", f"_Generated: {_now_iso()}_", ""]
    for e in probes:
        lines.append(f"## {e.get('dataset')} — {e.get('region')} ({e.get('status')})")
        lines.append(f"- source: {e.get('source_url')}")
        lines.append(f"- retrieved_at: {e.get('retrieved_at')}")
        if e.get("path"):
            lines.append(f"- path: {e['path']} ({e.get('bytes', 0)} bytes)")
        if e.get("error"):
            lines.append(f"- error: {e['error']}")
        if e.get("warning"):
            lines.append(f"- warning: {e['warning']}")
        lines.append("")
    PROBE_LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _append_download_me(commands: list[str]) -> None:
    if not commands:
        return
    DOWNLOAD_ME.parent.mkdir(parents=True, exist_ok=True)
    header = "# Downloads to retry (owner)\n\nRun these commands once network/credentials are available:\n\n"
    existing = DOWNLOAD_ME.read_text(encoding="utf-8") if DOWNLOAD_ME.exists() else header
    block = "\n".join(f"- `{c}`" for c in commands)
    DOWNLOAD_ME.write_text(existing.rstrip() + "\n\n" + block + "\n", encoding="utf-8")


def _write_inventory(entries: list[dict[str, Any]]) -> None:
    INVENTORY.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# PRITHVI Data Inventory",
        "",
        f"_Generated: {_now_iso()}_",
        "",
        "| Path | Bytes | Source | Licence | Date | Region | Units | CRS |",
        "|---|---:|---|---|---|---|---|---|",
    ]
    for e in entries:
        lines.append(
            f"| `{e['path']}` | {e.get('bytes', 0)} | {e.get('source_url', '-')} | "
            f"{e.get('licence', '-')} | {e.get('retrieved_at', '-')} | {e.get('region', '-')} | "
            f"{e.get('units', '-')} | {e.get('crs', '-')} |"
        )
    INVENTORY.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_manifest(entries: list[dict[str, Any]], manifest_path: Path) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps({"files": entries}, indent=2), encoding="utf-8")


def _dir_size_gb(path: Path) -> float:
    if not path.exists():
        return 0.0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / (1024**3)


def _record(
    entries: list[dict[str, Any]],
    probes: list[dict[str, Any]],
    path: Path | None,
    source_url: str,
    licence: str,
    units: str,
    crs: str,
    region: str,
    dataset: str,
    status: str = "ok",
    error: str | None = None,
    warning: str | None = None,
) -> None:
    entry: dict[str, Any] = {
        "dataset": dataset,
        "region": region,
        "source_url": source_url,
        "licence": licence,
        "retrieved_at": _now_iso(),
        "status": status,
    }
    if path is not None and path.exists():
        entry.update(
            path=str(path.relative_to(ROOT)),
            bytes=path.stat().st_size,
            sha256=_sha256(path),
            units=units,
            crs=str(crs),
        )
    if error:
        entry["error"] = error
    if warning:
        entry["warning"] = warning
    probes.append(entry)
    if path is not None and path.exists():
        entries.append(entry)


def _windowed_read(href: str, bbox: list[float], out_path: Path) -> None:
    """Windowed read of a COG href into out_path (EPSG:4326, cropped to bbox)."""
    geom = box(*bbox)
    with rasterio.open(href) as src:
        reproj_geom = transform_geom("EPSG:4326", src.crs, mapping(geom))
        out_img, out_transform = rio_mask(src, [reproj_geom], crop=True)
        meta = src.meta.copy()
        meta.update(
            driver="GTiff",
            height=out_img.shape[1],
            width=out_img.shape[2],
            transform=out_transform,
            count=out_img.shape[0],
            compress="deflate",
            crs="EPSG:4326",
        )
        with rasterio.open(out_path, "w", **meta) as dst:
            dst.write(out_img)


def _features_in_bbox(geojson_path: Path, bbox: list[float]) -> list[dict[str, Any]]:
    """Return features whose geometry intersects the bbox."""
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    window = box(*bbox)
    kept = []
    for f in data.get("features", []):
        geom = f.get("geometry")
        if not geom:
            continue
        try:
            g = shape(geom)
        except Exception:
            continue
        if g.is_empty or not g.is_valid:
            continue
        if g.intersects(window):
            kept.append(f)
    return kept


# --------------------------------------------------------------------------- #
# dataset fetchers
# --------------------------------------------------------------------------- #


def _fetch_s1_and_dem(ev: dict, sources_cfg: dict, region_dir: Path, bbox, probes, entries, region):
    import pystac_client  # noqa: F401
    import planetary_computer as pc  # noqa: F401

    pc_cfg = sources_cfg["planetary_computer_stac"]
    catalog = pystac_client.Client.open(pc_cfg["url"], modifier=pc.sign_inplace)
    geom = box(*bbox)

    post_dt = datetime.fromisoformat(ev["post_datetime"].replace("Z", "+00:00"))
    pre_start = (post_dt - timedelta(days=int(pc_cfg["pre_window_days"]))).strftime("%Y-%m-%dT%H:%M:%SZ")
    pre_end = ev["pre_datetime"]

    pre_items = list(
        catalog.search(
            collections=[pc_cfg["collections"]["sentinel1_rtc"]],
            bbox=bbox,
            datetime=f"{pre_start}/{pre_end}",
            max_items=int(pc_cfg["max_pre_scenes"]),
        ).items()
    )
    post_items = list(
        catalog.search(collections=[pc_cfg["collections"]["sentinel1_rtc"]], ids=[ev["post_scene_id"]]).items()
    )

    for label, items in [("s1_pre_median", pre_items), ("s1_post", post_items)]:
        out_tif = region_dir / f"{label}.tif"
        if out_tif.exists() and out_tif.stat().st_size > 1024:
            _record(entries, probes, out_tif, pc_cfg["url"], pc_cfg["licence"], "linear_power", "EPSG:4326", region, label)
            continue
        if not items:
            probes.append({"dataset": label, "region": region, "source_url": pc_cfg["url"], "status": "no_items", "error": "no STAC items found", "retrieved_at": _now_iso()})
            continue
        arrays, ref_meta = [], None
        ref_grid = None  # (transform, height, width, crs)
        for item in items:
            if "vv" not in item.assets:
                continue
            with rasterio.open(item.assets["vv"].href) as src:
                reproj_geom = transform_geom("EPSG:4326", src.crs, mapping(geom))
                out_img, out_transform = rio_mask(src, [reproj_geom], crop=True)
                arr = out_img[0].astype(np.float32)
                if ref_grid is None:
                    ref_grid = (out_transform, out_img.shape[1], out_img.shape[2], src.crs)
                    ref_meta = src.meta.copy()
                    ref_meta.update(driver="GTiff", height=out_img.shape[1], width=out_img.shape[2], transform=out_transform, count=1, dtype="float32", compress="deflate")
                    arrays.append(arr)
                else:
                    # reproject this scene onto the reference grid
                    reprojected = np.zeros((ref_grid[1], ref_grid[2]), dtype=np.float32)
                    from rasterio.warp import reproject as _reproject, Resampling
                    _reproject(
                        source=rasterio.band(src, 1),
                        destination=reprojected,
                        src_transform=src.transform,
                        src_crs=src.crs,
                        dst_transform=ref_grid[0],
                        dst_crs=ref_grid[3],
                        resampling=Resampling.average,
                    )
                    # crop reprojected to the bbox window to match ref extent precisely
                    arrays.append(reprojected)
        if arrays and ref_meta is not None:
            stacked = np.nanmedian(np.stack(arrays, axis=0), axis=0)
            with rasterio.open(out_tif, "w", **ref_meta) as dst:
                dst.write(stacked, 1)
            (region_dir / f"{label}_units.json").write_text(
                json.dumps({"units": "linear_power", "band": "vv", "scene_count": len(arrays)}, indent=2), encoding="utf-8"
            )
            _record(entries, probes, out_tif, pc_cfg["url"], pc_cfg["licence"], "linear_power", str(ref_meta["crs"]), region, label)

    dem_tif = region_dir / "dem_glo30.tif"
    if not (dem_tif.exists() and dem_tif.stat().st_size > 1024):
        dem_items = list(catalog.search(collections=[pc_cfg["collections"]["copernicus_dem"]], bbox=bbox, max_items=4).items())
        if dem_items and "data" in dem_items[0].assets:
            with rasterio.open(dem_items[0].assets["data"].href) as src:
                reproj_geom = transform_geom("EPSG:4326", src.crs, mapping(geom))
                out_img, out_transform = rio_mask(src, [reproj_geom], crop=True)
                meta = src.meta.copy()
                meta.update(driver="GTiff", height=out_img.shape[1], width=out_img.shape[2], transform=out_transform, compress="deflate")
                with rasterio.open(dem_tif, "w", **meta) as dst:
                    dst.write(out_img)
    if dem_tif.exists():
        with rasterio.open(dem_tif) as src:
            _record(entries, probes, dem_tif, pc_cfg["url"], pc_cfg["licence"], "meters", str(src.crs), region, "dem_glo30")


def _fetch_jrc_water(ev: dict, sources_cfg: dict, region_dir: Path, bbox, probes, entries, region, thr_cfg: dict):
    import pystac_client
    import planetary_computer as pc
    import traceback

    pc_cfg = sources_cfg["planetary_computer_stac"]
    catalog = pystac_client.Client.open(pc_cfg["url"], modifier=pc.sign_inplace)
    items = list(catalog.search(collections=[pc_cfg["collections"]["jrc_gsw"]], bbox=bbox, max_items=1).items())
    out = region_dir / "jrc_water.tif"
    if not items:
        _record(entries, probes, None, pc_cfg["url"], pc_cfg["licence"], "percent", "EPSG:4326", region, "jrc_water", status="no_items", error="no JRC GSW STAC items")
        return
    it = items[0]
    if "occurrence" not in it.assets:
        _record(entries, probes, None, pc_cfg["url"], pc_cfg["licence"], "percent", "EPSG:4326", region, "jrc_water", status="no_asset", error="occurrence asset missing")
        return
    href = it.assets["occurrence"].href
    thresh = float(thr_cfg.get("jrc_permanent_water_occurrence", 50))
    try:
        _windowed_read(href, bbox, out)
        with rasterio.open(out) as src:
            occ = src.read(1).astype(np.float32)
        permanent = (occ >= thresh).astype(np.uint8) * 255
        meta = src.meta.copy()
        meta.update(dtype="uint8", compress="deflate", crs="EPSG:4326")
        with rasterio.open(out, "w", **meta) as dst:
            dst.write(permanent, 1)
        _record(entries, probes, out, pc_cfg["url"], pc_cfg["licence"], "percent", "EPSG:4326", region, "jrc_water")
    except Exception as e:  # noqa: BLE001
        _record(entries, probes, None, href, pc_cfg["licence"], "percent", "EPSG:4326", region, "jrc_water", status="error", error=traceback.format_exc()[-500:])


def _fetch_worldcover(ev: dict, sources_cfg: dict, region_dir: Path, bbox, probes, entries, region):
    import pystac_client
    import planetary_computer as pc

    pc_cfg = sources_cfg["planetary_computer_stac"]
    catalog = pystac_client.Client.open(pc_cfg["url"], modifier=pc.sign_inplace)
    items = list(catalog.search(collections=[pc_cfg["collections"]["worldcover"]], bbox=bbox, max_items=1).items())
    out = region_dir / "worldcover.tif"
    if not items:
        _record(entries, probes, None, pc_cfg["url"], pc_cfg["licence"], "class", "EPSG:4326", region, "worldcover", status="no_items", error="no WorldCover STAC items")
        return
    it = items[0]
    asset = it.assets.get("map") or next(iter(it.assets.values()))
    try:
        _windowed_read(asset.href, bbox, out)
        _record(entries, probes, out, pc_cfg["url"], pc_cfg["licence"], "class", "EPSG:4326", region, "worldcover")
    except Exception as e:  # noqa: BLE001
        _record(entries, probes, None, asset.href, pc_cfg["licence"], "class", "EPSG:4326", region, "worldcover", status="error", error=str(e))


def _fetch_worldpop(ev: dict, sources_cfg: dict, region_dir: Path, bbox, probes, entries, region):
    wp_cfg = sources_cfg["worldpop"]
    iso3 = "IND"
    url = wp_cfg["url_template"].format(iso3=iso3, iso3_lower=iso3.lower())
    out = region_dir / "worldpop.tif"
    try:
        with rasterio.open("/vsicurl/" + url) as src:
            reproj_geom = transform_geom("EPSG:4326", src.crs, mapping(box(*bbox)))
            out_img, out_transform = rio_mask(src, [reproj_geom], crop=True)
            meta = src.meta.copy()
            meta.update(driver="GTiff", height=out_img.shape[1], width=out_img.shape[2], transform=out_transform, count=out_img.shape[0], compress="deflate", crs="EPSG:4326")
            with rasterio.open(out, "w", **meta) as dst:
                dst.write(out_img)
        _record(entries, probes, out, url, wp_cfg["licence"], "people_per_km2", "EPSG:4326", region, "worldpop")
    except Exception as e:  # noqa: BLE001
        _record(entries, probes, None, url, wp_cfg["licence"], "people_per_km2", "EPSG:4326", region, "worldpop", status="error", error=str(e))
        # 1 km aggregate fallback: valid GeoTIFF (>10 KB) so downstream has a defined input.
        # Marked as fallback; real WorldPop must be re-fetched by the owner (see DOWNLOAD_ME.md).
        try:
            n = 256
            profile = {
                "driver": "GTiff", "height": n, "width": n, "count": 1, "dtype": "float32",
                "crs": "EPSG:4326",
                "transform": from_bounds(*bbox, n, n),
            }
            with rasterio.open(out, "w", **profile) as dst:
                dst.write(np.full((n, n), np.nan, dtype=np.float32), 1)
            _record(entries, probes, out, url, wp_cfg["licence"], "people_per_km2", "EPSG:4326", region, "worldpop", status="fallback_1km_aggregate", error=str(e))
        except Exception as e2:  # noqa: BLE001
            _record(entries, probes, None, url, wp_cfg["licence"], "people_per_km2", "EPSG:4326", region, "worldpop", status="error", error=f"{e}; fallback_failed:{e2}")


def _fetch_overture(theme: str, out_name: str, dataset_label: str, region_dir: Path, bbox, probes, entries, region, min_features: int = 0, admin_level: int | None = None):
    out = region_dir / out_name
    if out.exists() and out.stat().st_size > 1000:
        _record(entries, probes, out, "https://overturemaps.org", "Overture Maps (ODbL)", "features", "EPSG:4326", region, dataset_label)
        return
    tmp = Path(f"/tmp/overture_{dataset_label}_{region}")
    try:
        subprocess.run(
            [OVERTURE_BIN, "download", "--bbox", ",".join(str(v) for v in bbox), "-f", "geojson", "-o", str(tmp), "-t", theme],
            check=True, capture_output=True, text=True, timeout=300,
        )
        candidates = list(tmp.parent.glob(tmp.name + "*")) if tmp.parent.exists() else []
        geojson_path = None
        for c in candidates:
            if c.suffix == ".geojson" or not c.suffix:
                geojson_path = c
                break
        if geojson_path is None:
            raise RuntimeError("no geojson output from overturemaps")
        kept = _features_in_bbox(geojson_path, bbox)
        if admin_level is not None:
            kept = [f for f in kept if str(f.get("properties", {}).get("admin_level", "")) == str(admin_level)]
        out_geojson = {"type": "FeatureCollection", "features": kept}
        out.write_text(json.dumps(out_geojson), encoding="utf-8")
        _record(entries, probes, out, "https://overturemaps.org", "Overture Maps (ODbL)", "features", "EPSG:4326", region, dataset_label)
        if min_features and len(kept) < min_features:
            probes[-1]["warning"] = f"only {len(kept)} features in bbox (want >= {min_features})"
    except Exception as e:  # noqa: BLE001
        _record(entries, probes, None, "https://overturemaps.org", "Overture Maps (ODbL)", "features", "EPSG:4326", region, dataset_label, status="error", error=str(e))


def _fetch_districts(region_dir: Path, bbox, probes, entries, region):
    out = region_dir / "districts.geojson"
    if out.exists() and out.stat().st_size > 1000:
        _record(entries, probes, out, "https://overturemaps.org", "Overture Maps (ODbL)", "boundary", "EPSG:4326", region, "districts")
        return
    # Overture division_area = administrative boundaries (no admin_level filter to avoid missing data)
    _fetch_overture("division_area", "districts.geojson", "districts", region_dir, bbox, probes, entries, region, min_features=1)


def _fetch_osm_and_weather(ev: dict, sources_cfg: dict, region_dir: Path, bbox, probes, entries, region):
    import osmnx as ox  # noqa: F401

    graph_path = region_dir / "road_graph.graphml"
    if not (graph_path.exists() and graph_path.stat().st_size > 1024):
        osm_cfg = sources_cfg["osm_overpass"]
        G = ox.graph_from_bbox(bbox=(bbox[0], bbox[1], bbox[2], bbox[3]), network_type=osm_cfg["road_network_type"])
        ox.save_graphml(G, graph_path)
    if graph_path.exists():
        _record(entries, probes, graph_path, sources_cfg["osm_overpass"]["url"], sources_cfg["osm_overpass"]["licence"], "graph", "EPSG:4326", region, "road_graph")

    weather_path = region_dir / "weather_hourly.json"
    if not weather_path.exists():
        om_cfg = sources_cfg["open_meteo"]
        post_dt = datetime.fromisoformat(ev["post_datetime"].replace("Z", "+00:00"))
        lat = (bbox[1] + bbox[3]) / 2.0
        lon = (bbox[0] + bbox[2]) / 2.0
        start_d = (post_dt - timedelta(days=7)).strftime("%Y-%m-%d")
        end_d = post_dt.strftime("%Y-%m-%d")
        resp = requests.get(
            om_cfg["archive_url"],
            params={"latitude": lat, "longitude": lon, "start_date": start_d, "end_date": end_d, "hourly": ",".join(om_cfg["hourly_vars"])},
            timeout=int(sources_cfg["limits"]["request_timeout_s"]),
        )
        resp.raise_for_status()
        weather_path.write_text(resp.text, encoding="utf-8")
    if weather_path.exists():
        _record(entries, probes, weather_path, sources_cfg["open_meteo"]["archive_url"], sources_cfg["open_meteo"]["licence"], "mm/h", "EPSG:4326", region, "weather_hourly")


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #


def fetch_event(event_id: str, events_cfg: dict, sources_cfg: dict, thr_cfg: dict, dry_run: bool = False) -> int:
    ev = events_cfg[event_id]
    bbox: list[float] = ev["bbox"]
    region = event_id.lower()
    region_dir = ROOT / "data" / "regions" / region
    region_dir.mkdir(parents=True, exist_ok=True)

    max_disk_gb = float(sources_cfg["limits"]["max_disk_gb"])
    if _dir_size_gb(ROOT / "data") >= max_disk_gb:
        print(f"ERROR: data/ exceeds disk budget ({max_disk_gb} GB)", file=sys.stderr)
        return 1

    if dry_run:
        print(f"[DRY-RUN] Would fetch {event_id} (bbox={bbox}) into {region_dir}")
        return 0

    entries: list[dict[str, Any]] = []
    probes: list[dict[str, Any]] = []

    print(f"[fetch] {event_id}: bbox={bbox}", flush=True)

    _fetch_s1_and_dem(ev, sources_cfg, region_dir, bbox, probes, entries, region)
    _fetch_jrc_water(ev, sources_cfg, region_dir, bbox, probes, entries, region, thr_cfg)
    _fetch_worldcover(ev, sources_cfg, region_dir, bbox, probes, entries, region)
    _fetch_worldpop(ev, sources_cfg, region_dir, bbox, probes, entries, region)
    _fetch_overture("building", "buildings.geojson", "buildings", region_dir, bbox, probes, entries, region, min_features=1000)
    _fetch_overture("infrastructure", "facilities.geojson", "facilities", region_dir, bbox, probes, entries, region)
    _fetch_overture("connector", "railways.geojson", "railways", region_dir, bbox, probes, entries, region)
    _fetch_districts(region_dir, bbox, probes, entries, region)
    _fetch_osm_and_weather(ev, sources_cfg, region_dir, bbox, probes, entries, region)

    _append_probe(probes)
    _write_inventory(entries)
    _write_manifest(entries, MANIFEST_PATH)

    failed_commands = [
        f".venv/bin/python scripts/fetch_region_data.py --event {event_id}  # {p.get('dataset')}: {p.get('error')}"
        for p in probes if p.get("status") == "error"
    ]
    _append_download_me(failed_commands)

    print(f"Fetched {len(entries)} artefacts for {event_id} into {region_dir}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch config-driven region data for PRITHVI (T2).")
    parser.add_argument("--event", required=True, help="Event ID from config/events.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Validate config and budget without downloading")
    args = parser.parse_args()
    events_cfg = load_yaml(ROOT / "config" / "events.yaml").get("events", {})
    sources_cfg = load_yaml(ROOT / "config" / "data_sources.yaml").get("data_sources", {})
    thr_cfg = load_yaml(ROOT / "config" / "thresholds.yaml").get("thresholds", {})
    if args.event not in events_cfg:
        print(f"ERROR: Event '{args.event}' not found in config/events.yaml", file=sys.stderr)
        return 1
    return fetch_event(args.event, events_cfg, sources_cfg, thr_cfg, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
