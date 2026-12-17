"""Config-driven Region Builder for PRITHVI."""

from __future__ import annotations

import json
import math
import pathlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import GeoError, IngestError
from prithvi_core.geo import UtmZone, select_utm_zone, validate_wgs84
from prithvi_core.provenance import Provenance
from prithvi_ingest.osm import OsmAdapter
from prithvi_ingest.registry import DataSourceRegistry
from prithvi_ingest.stac import StacAdapter

EARTH_RADIUS_KM = 6371.0088


def compute_bbox_area_km2(bbox: tuple[float, float, float, float]) -> float:
    """Compute approximate spherical surface area of a WGS84 bounding box in km^2."""
    min_lon, min_lat, max_lon, max_lat = bbox
    dlon = math.radians(max_lon - min_lon)
    sin_lat1 = math.sin(math.radians(min_lat))
    sin_lat2 = math.sin(math.radians(max_lat))
    return (EARTH_RADIUS_KM**2) * abs(dlon) * abs(sin_lat2 - sin_lat1)


@dataclass(frozen=True)
class Region:
    """Geographic region definition with auto-selected local UTM CRS."""

    id: str
    name: str
    bbox: tuple[float, float, float, float]
    hazards_enabled: tuple[str, ...] = ("flood", "wildfire", "weather")
    max_area_km2: float = 500000.0
    crs: str = field(default="")

    def __post_init__(self) -> None:
        min_lon, min_lat, max_lon, max_lat = self.bbox
        validate_wgs84(min_lon, min_lat)
        validate_wgs84(max_lon, max_lat)
        if min_lon >= max_lon or min_lat >= max_lat:
            raise GeoError(
                "Invalid bbox: min coordinates must be strictly less than max coordinates",
                details={"bbox": self.bbox},
            )
        area = compute_bbox_area_km2(self.bbox)
        if area > self.max_area_km2:
            raise GeoError(
                f"Region area {area:.1f} km^2 exceeds max_area_km2={self.max_area_km2:.1f}",
                details={"region_id": self.id, "area_km2": area},
            )
        if not self.crs:
            center_lon = (min_lon + max_lon) / 2.0
            center_lat = (min_lat + max_lat) / 2.0
            utm = select_utm_zone(center_lon, center_lat)
            object.__setattr__(self, "crs", f"EPSG:{utm.epsg}")


@dataclass(frozen=True)
class DataQualityReport:
    """Quality and coverage summary for a built region."""

    region_id: str
    coverage_pct: float
    warnings: tuple[str, ...]
    missing_layers: tuple[str, ...]
    is_valid: bool


@dataclass(frozen=True)
class RegionManifest:
    """Complete manifest produced by RegionBuilder."""

    region: Region
    utm_zone: UtmZone
    area_km2: float
    terrain_products: dict[str, Any]
    graph_stats: dict[str, int]
    quality_report: DataQualityReport
    provenance: Provenance
    data_dir: str


class RegionBuilder:
    """Builds a RegionManifest and writes region artifacts under data/regions/<id>/."""

    def __init__(self, data_root: pathlib.Path | str | None = None) -> None:
        if data_root is None:
            self.data_root = pathlib.Path(__file__).resolve().parents[4] / "data" / "regions"
        else:
            self.data_root = pathlib.Path(data_root)

    def build(
        self,
        region: Region,
        *,
        osm_elements: list[dict[str, Any]] | None = None,
        dem_available: bool | None = None,
        dem_resolution_m: int = 30,
        stac_adapter: StacAdapter | None = None,
        osm_adapter: OsmAdapter | None = None,
    ) -> RegionManifest:
        min_lon, min_lat, max_lon, max_lat = region.bbox
        center_lon = (min_lon + max_lon) / 2.0
        center_lat = (min_lat + max_lat) / 2.0
        utm = select_utm_zone(center_lon, center_lat)
        area_km2 = compute_bbox_area_km2(region.bbox)

        warnings: list[str] = []
        missing_layers: list[str] = []

        # Attempt real DEM/STAC fetch if dem_available is not explicitly provided
        resolved_dem = False
        if dem_available is not None:
            resolved_dem = dem_available
        else:
            try:
                reg = DataSourceRegistry.from_yaml()
                elev_cfg = reg.get("elevation").raw
                endpoint = elev_cfg.get("endpoint_url")
                if endpoint and stac_adapter is not None:
                    stac_adapter.fetch_items(str(endpoint))
                    resolved_dem = True
                else:
                    warnings.append("No elevation endpoint_url configured; DEM not fetched")
            except (IngestError, Exception) as exc:
                warnings.append(f"DEM fetch failed: {exc}")

        # Attempt real OSM fetch if osm_elements not explicitly provided
        elements: list[dict[str, Any]] = list(osm_elements) if osm_elements is not None else []
        if osm_elements is None:
            try:
                reg = DataSourceRegistry.from_yaml()
                osm_cfg = reg.raw if hasattr(reg, "raw") else {}
                if "osm" in reg.list_sources():
                    osm_endpoint = reg.get("osm").raw.get("endpoint_url")
                    if osm_endpoint and osm_adapter is not None:
                        res = osm_adapter.fetch_overpass(str(osm_endpoint))
                        elements = list(res.data.get("elements", []))
            except (IngestError, Exception) as exc:
                warnings.append(f"OSM fetch failed: {exc}")

        nodes = sum(1 for el in elements if el.get("type") == "node")
        edges = sum(1 for el in elements if el.get("type") == "way")

        if not resolved_dem:
            missing_layers.append("dem")
            warnings.append("DEM layer unavailable; terrain products degraded")
        if not elements:
            missing_layers.append("osm_graph")
            warnings.append("No OSM road/rail elements available; graph is empty")

        coverage_pct = (
            100.0 if (resolved_dem and elements) else (50.0 if (resolved_dem or elements) else 0.0)
        )
        quality_report = DataQualityReport(
            region_id=region.id,
            coverage_pct=coverage_pct,
            warnings=tuple(warnings),
            missing_layers=tuple(missing_layers),
            is_valid=resolved_dem,
        )

        terrain_products = {
            "dem_available": resolved_dem,
            "dem_resolution_m": dem_resolution_m if resolved_dem else None,
            "slope_available": resolved_dem,
            "aspect_available": resolved_dem,
            "crs": region.crs,
        }

        region_dir = self.data_root / region.id
        region_dir.mkdir(parents=True, exist_ok=True)
        (region_dir / "graph.json").write_text(
            json.dumps({"elements": elements, "nodes": nodes, "edges": edges}, indent=2),
            encoding="utf-8",
        )
        (region_dir / "dem_meta.json").write_text(
            json.dumps(terrain_products, indent=2),
            encoding="utf-8",
        )

        provenance = Provenance(
            source_id="region_builder",
            retrieved_at=datetime.now(tz=UTC),
            kind="derived",
            confidence=1.0 if resolved_dem else 0.25,
            notes=f"Built region {region.id} in {region.crs}",
        )

        manifest = RegionManifest(
            region=region,
            utm_zone=utm,
            area_km2=area_km2,
            terrain_products=terrain_products,
            graph_stats={"nodes": nodes, "edges": edges},
            quality_report=quality_report,
            provenance=provenance,
            data_dir=str(region_dir),
        )
        (region_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "id": region.id,
                    "name": region.name,
                    "bbox": list(region.bbox),
                    "crs": region.crs,
                    "area_km2": area_km2,
                    "graph_stats": manifest.graph_stats,
                    "terrain_products": terrain_products,
                    "coverage_pct": coverage_pct,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return manifest
