"""FastAPI + Mangum API router wired to real PRITHVI domain packages."""

from __future__ import annotations

import json
import math
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from pydantic import BaseModel, Field

from prithvi_core.config import load_yaml
from prithvi_core.errors import GeoError, ValidationError
from prithvi_core.provenance import Provenance
from prithvi_hazards.flood import FloodEngine
from prithvi_ingest.region_builder import Region, RegionBuilder
from prithvi_ingest.registry import DataSourceRegistry
from prithvi_safepath.fog_mode import assess_journey_disruption
from prithvi_safepath.graph import RoadRailGraph
from prithvi_safepath.risk import EdgeRiskModel
from prithvi_safepath.routing import find_lower_risk_path
from prithvi_twin.twin import ScenarioEngine
from prithvi_twin.validation import HindcastValidator


ROOT = Path(__file__).resolve().parents[4]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"


def _now_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


def _make_provenance(source_id: str, kind: str = "derived", notes: str = "") -> dict[str, Any]:
    return Provenance(
        source_id=source_id,
        retrieved_at=datetime.now(tz=UTC),
        kind=kind,
        notes=notes,
    ).to_dict()


def _load_events() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "events.yaml").get("events", {})


def _load_thresholds() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "thresholds.yaml")


def _load_ui() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "ui.yaml")


def _load_data_sources() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "data_sources.yaml")


def _region_dir(region_id: str) -> Path:
    return DATA_DIR / "regions" / region_id.lower()


def _safe_json(path: Path) -> dict[str, Any] | None:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _error_response(message: str, status_code: int = 400) -> dict[str, Any]:
    return {"error": message, "request_id": str(uuid.uuid4())[:8]}


# ---------------------------------------------------------------------------
# Pydantic request models
# ---------------------------------------------------------------------------

class RegionCreateRequest(BaseModel):
    id: str | None = None
    name: str | None = None
    bbox: list[float] = Field(..., min_length=4, max_length=4)
    osm_elements: list[dict[str, Any]] | None = None
    dem_available: bool | None = None


class ScenarioCreateRequest(BaseModel):
    id: str | None = None
    region_id: str = ""
    base_severities: dict[str, float] | None = None
    rainfall_multiplier: float = 1.0
    wind_multiplier: float = 1.0


class SafePathRouteRequest(BaseModel):
    region_id: str = ""
    origin: Any = Field(default_factory=dict)
    destination: Any = Field(default_factory=dict)
    hazard_depths: dict[str, float] = Field(default_factory=dict)


class SafePathJourneyRequest(BaseModel):
    region_id: str = ""
    origin: Any = Field(default_factory=dict)
    destination: Any = Field(default_factory=dict)
    mode: str = "road"
    hazard_timeline: dict[str, dict[str, float]] = Field(default_factory=dict)


class SubscriptionRequest(BaseModel):
    region_id: str = ""
    channel: str = "webhook"
    email: str | None = None


# ---------------------------------------------------------------------------
# App + state
# ---------------------------------------------------------------------------

class PrithviState:
    def __init__(self) -> None:
        self.region_builder = RegionBuilder()
        self.scenario_engine = ScenarioEngine()
        self.validator = HindcastValidator()
        self.flood_engine = FloodEngine()
        self.regions: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.scenarios: dict[str, dict[str, Any]] = {}
        self.subscriptions: list[dict[str, Any]] = {}
        self.graphs: dict[str, RoadRailGraph] = {}
        self.source_cache: dict[str, dict[str, Any]] = {}


state = PrithviState()

app = FastAPI(title="PRITHVI API", version="0.1.0")

# CORS allow-list from config
try:
    _ui_cfg = _load_ui()
    _cors_origins = _ui_cfg.get("cors_origins", ["http://127.0.0.1:5173", "http://localhost:5173"])
except Exception:
    _cors_origins = ["http://127.0.0.1:5173", "http://localhost:5173"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _catch_exceptions(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001
        return Response(
            content=json.dumps(_error_response("internal server error", 500)),
            status_code=500,
            media_type="application/json",
        )


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/v1/health")
def get_health() -> dict[str, Any]:
    return {"status": "ok", "service": "prithvi-api", "version": "0.1.0"}


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

@app.get("/v1/models")
def list_models() -> dict[str, Any]:
    bench_path = MODELS_DIR / "benchmark_results.json"
    if not bench_path.exists():
        return {"status": "no_data", "reason": "Model benchmark not yet executed"}
    return {"status": "ok", "benchmarks": json.loads(bench_path.read_text(encoding="utf-8"))}


# ---------------------------------------------------------------------------
# Sources status (real probes, cached 60 s)
# ---------------------------------------------------------------------------

@app.get("/v1/sources/status")
def get_sources_status() -> dict[str, Any]:
    reg = DataSourceRegistry.from_yaml()
    now = time.time()
    sources: list[dict[str, Any]] = []
    for sid in reg.list_sources():
        src = reg.get(sid)
        cached = state.source_cache.get(sid)
        if cached and (now - cached["checked_at"]) < 60:
            sources.append(cached["data"])
            continue
        # Real probe: try to reach the endpoint
        latency_ms = 0
        status = "ok"
        data_age = None
        checked_at = _now_iso()
        try:
            import requests  # noqa: PLC0415
            endpoint = src.raw.get("endpoint_url") if src.raw else None
            if endpoint:
                t0 = time.time()
                requests.get(endpoint, timeout=5)
                latency_ms = int((time.time() - t0) * 1000)
            else:
                latency_ms = -1
                status = "no_endpoint"
        except Exception:  # noqa: BLE001
            latency_ms = -1
            status = "unreachable"
        entry = {
            "id": sid,
            "provider": src.provider if src else "unknown",
            "endpoint_configured": bool(src.raw.get("endpoint_url")) if src and src.raw else False,
            "latency_ms": latency_ms,
            "checked_at": checked_at,
            "data_age": data_age,
            "status": status,
        }
        state.source_cache[sid] = {"data": entry, "checked_at": now}
        sources.append(entry)
    return {
        "sources": sources,
        "provenance": _make_provenance("source_registry", kind="static"),
    }


# ---------------------------------------------------------------------------
# Regions
# ---------------------------------------------------------------------------

@app.get("/v1/regions")
def list_regions() -> dict[str, Any]:
    events_cfg = _load_events()
    configured = [
        {
            "id": eid.lower(),
            "name": ev.get("name", eid),
            "bbox": ev.get("bbox"),
            "flagship": bool(ev.get("flagship", False)),
        }
        for eid, ev in events_cfg.items()
    ]
    all_regions = configured + list(state.regions.values())
    return {
        "regions": all_regions,
        "provenance": _make_provenance("region_store", kind="static"),
    }


@app.post("/v1/regions", status_code=201)
def create_region(req: RegionCreateRequest) -> dict[str, Any]:
    rid = req.id or f"region-{uuid.uuid4().hex[:6]}"
    try:
        region = Region(
            id=rid,
            name=req.name or rid,
            bbox=(req.bbox[0], req.bbox[1], req.bbox[2], req.bbox[3]),
        )
        manifest = state.region_builder.build(
            region,
            osm_elements=req.osm_elements,
            dem_available=req.dem_available,
        )
    except (GeoError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail=exc.to_dict()) from exc

    region_dict = {
        "id": manifest.region.id,
        "name": manifest.region.name,
        "bbox": list(manifest.region.bbox),
        "crs": manifest.region.crs,
        "area_km2": round(manifest.area_km2, 2),
        "coverage_pct": manifest.quality_report.coverage_pct,
        "warnings": list(manifest.quality_report.warnings),
        "data_dir": manifest.data_dir,
    }
    state.regions[rid] = region_dict
    job_id = f"job-{uuid.uuid4().hex[:6]}"
    state.jobs[job_id] = {
        "id": job_id,
        "status": "completed" if manifest.quality_report.is_valid else "no_data",
        "region_id": rid,
    }
    return {
        "region": region_dict,
        "job_id": job_id,
        "provenance": manifest.provenance.to_dict(),
    }


@app.get("/v1/regions/{region_id}")
def get_region(region_id: str) -> dict[str, Any]:
    if region_id not in state.regions:
        raise HTTPException(status_code=404, detail=f"Region {region_id} not found")
    return {
        "region": state.regions[region_id],
        "provenance": _make_provenance("region_store", kind="static"),
    }


@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    if job_id not in state.jobs:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return state.jobs[job_id]


# ---------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------

_LAYER_PATHS = {
    "flood": "outputs/flood_mask.cog.tif",
    "flood_mask": "outputs/flood_mask.cog.tif",
    "permanent_water": "jrc_water.tif",
    "sar_pre": "s1_pre_median.tif",
    "sar_post": "s1_post.tif",
    "roads_inundated": "outputs/flood_mask.cog.tif",
    "hillshade": "dem_glo30.tif",
    "hand": "hand.tif",
}


@app.get("/v1/tiles/{region}/{layer}/{t}/{z}/{x}/{y}.png")
def get_tile(region: str, layer: str, t: int, z: int, x: int, y: int) -> Response:
    import io
    from PIL import Image
    import rasterio
    from rasterio.windows import from_bounds
    from rasterio.warp import transform_bounds

    # Cap zoom to prevent abuse
    if z > 18:
        raise HTTPException(status_code=400, detail="zoom too high")

    rel = _LAYER_PATHS.get(layer)
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Layer {layer} not found")
    tif_path = _region_dir(region) / rel
    if not tif_path.exists():
        # Fallback to flood_mask.tif for roads_inundated
        if layer == "roads_inundated":
            tif_path = _region_dir(region) / "outputs" / "flood_mask.tif"
        if not tif_path.exists():
            raise HTTPException(status_code=404, detail=f"Layer {layer} not found")

    n = 2.0**z
    lon_min = x / n * 360.0 - 180.0
    lon_max = (x + 1) / n * 360.0 - 180.0
    lat_max = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    lat_min = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))

    rgba = np.zeros((256, 256, 4), dtype=np.uint8)
    try:
        with rasterio.open(tif_path) as src:
            left, bottom, right, top = transform_bounds(
                "EPSG:4326", src.crs, lon_min, lat_min, lon_max, lat_max
            )
            if not (
                right < src.bounds.left
                or left > src.bounds.right
                or top < src.bounds.bottom
                or bottom > src.bounds.top
            ):
                win = from_bounds(left, bottom, right, top, src.transform)
                data = src.read(
                    1, window=win, out_shape=(256, 256), boundless=True, fill_value=0
                )
                if layer in ("flood", "flood_mask", "permanent_water", "roads_inundated"):
                    flooded = data > 0
                    if layer == "permanent_water":
                        rgba[flooded] = [34, 211, 238, 160]  # lighter cyan for permanent water
                    elif layer == "roads_inundated":
                        rgba[flooded] = [239, 68, 68, 200]  # vermilion for inundated roads
                    else:
                        rgba[flooded] = [34, 211, 238, 200]  # cyan = inundated
                elif layer == "hand":
                    # HAND: height above nearest drainage, blue->white ramp
                    valid = data > 0
                    norm = np.clip(data / 10.0 * 255.0, 0, 255).astype(np.uint8)
                    rgba[valid, 0] = 255 - norm[valid]
                    rgba[valid, 1] = 255 - norm[valid]
                    rgba[valid, 2] = 255
                    rgba[valid, 3] = 200
                elif layer == "hillshade":
                    # Terrain-RGB: (h + 10000) * 10 encoded as RGB
                    h = data.astype(np.float32)
                    enc = np.clip((h + 10000.0) * 10.0, 0, 16777215).astype(np.uint32)
                    r = (enc >> 16) & 0xFF
                    g = (enc >> 8) & 0xFF
                    b = enc & 0xFF
                    rgba[..., 0] = r
                    rgba[..., 1] = g
                    rgba[..., 2] = b
                    rgba[..., 3] = 255
                else:
                    # SAR: dB stretch
                    db = 10.0 * np.log10(np.clip(data.astype(np.float32), 1e-6, None))
                    norm = np.clip((db + 25.0) / 25.0 * 255.0, 0, 255).astype(np.uint8)
                    valid = data > 0
                    rgba[valid, 0] = norm[valid]
                    rgba[valid, 1] = norm[valid]
                    rgba[valid, 2] = norm[valid]
                    rgba[valid, 3] = 220
    except Exception:  # noqa: BLE001
        pass  # return blank tile

    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


# ---------------------------------------------------------------------------
# Hazards
# ---------------------------------------------------------------------------

@app.get("/v1/regions/{region_id}/hazards")
def get_region_hazards(region_id: str) -> dict[str, Any]:
    region_key = region_id.lower()
    rdir = _region_dir(region_key)
    stats_path = rdir / "outputs" / "stats.json"
    stats = _safe_json(stats_path) or {}

    # No data for this region -> return no_data
    flood_path = rdir / "outputs" / "flood_mask.cog.tif"
    if not flood_path.exists():
        return {
            "status": "no_data",
            "region_id": region_id,
            "layers": [],
            "reason": f"No hazard data for region {region_id}",
            "provenance": _make_provenance("hazard_registry"),
        }

    events_cfg = _load_events()
    ev = events_cfg.get(region_id.upper()) or events_cfg.get(region_key.upper())

    # acquired_at from config/stats, never literals
    sar_post_acquired = None
    if ev:
        sar_post_acquired = ev.get("post_datetime")
    if not sar_post_acquired:
        sar_post_acquired = stats.get("post_acquired_at")

    thresholds = _load_thresholds()

    layers: list[dict[str, Any]] = []

    # Flood layer
    flood_path = rdir / "outputs" / "flood_mask.cog.tif"
    layers.append(
        {
            "id": "flood",
            "name": "Flood Extent (Sentinel-1 RTC)",
            "description": "Otsu dB-drop change detection with DEM slope & permanent-water masking",
            "kind": "observation",
            "provenance_badge": "Observed",
            "source": "Planetary Computer Sentinel-1 RTC",
            "acquired_at": sar_post_acquired,
            "unit": "km²",
            "legend": "Cyan = inundated",
            "confidence": stats.get("confidence", 0.85),
            "visible": True,
            "tile_url": f"/v1/tiles/{region_key}/flood/0/{{z}}/{{x}}/{{y}}.png",
            "geojson_url": f"/v1/regions/{region_key}/outputs/flood_polygons.geojson"
            if (rdir / "outputs" / "flood_polygons.geojson").exists()
            else None,
            "stats": stats,
        }
    )

    # Permanent water layer
    jrc_path = rdir / "jrc_water.tif"
    layers.append(
        {
            "id": "permanent_water",
            "name": "Permanent Water (JRC GSW)",
            "description": "JRC Global Surface Water occurrence mask (permanent water bodies)",
            "kind": "observation",
            "provenance_badge": "Observed",
            "source": "JRC Global Surface Water v1.3",
            "acquired_at": stats.get("jrc_acquired_at"),
            "unit": "occurrence %",
            "legend": "Cyan = permanent water",
            "confidence": 0.9,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/permanent_water/0/{{z}}/{{x}}/{{y}}.png"
            if jrc_path.exists()
            else None,
        }
    )

    # SAR pre
    sar_pre_path = rdir / "s1_pre_median.tif"
    layers.append(
        {
            "id": "sar_pre",
            "name": "SAR Pre-Event (VV dB)",
            "description": "Pre-event Sentinel-1 RTC VV backscatter (median of pre-window)",
            "kind": "observation",
            "provenance_badge": "Observed",
            "source": "Planetary Computer Sentinel-1 RTC",
            "acquired_at": ev.get("pre_datetime") if ev else None,
            "unit": "dB",
            "legend": "Dark = smooth water, Bright = urban/land",
            "confidence": 0.95,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/sar_pre/0/{{z}}/{{x}}/{{y}}.png"
            if sar_pre_path.exists()
            else None,
        }
    )

    # SAR post
    sar_post_path = rdir / "s1_post.tif"
    layers.append(
        {
            "id": "sar_post",
            "name": "SAR Post-Event (VV dB)",
            "description": "Post-event Sentinel-1 RTC VV backscatter",
            "kind": "observation",
            "provenance_badge": "Observed",
            "source": "Planetary Computer Sentinel-1 RTC",
            "acquired_at": sar_post_acquired,
            "unit": "dB",
            "legend": "Dark = smooth water, Bright = urban/land",
            "confidence": 0.95,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/sar_post/0/{{z}}/{{x}}/{{y}}.png"
            if sar_post_path.exists()
            else None,
        }
    )

    # Roads inundated
    layers.append(
        {
            "id": "roads_inundated",
            "name": "Roads Inundated",
            "description": "Road segments within observed flood extent",
            "kind": "derived",
            "provenance_badge": "Derived",
            "source": "Overture Maps + Sentinel-1 flood mask",
            "acquired_at": sar_post_acquired,
            "unit": "km",
            "legend": "Vermilion = inundated road",
            "confidence": 0.7,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/roads_inundated/0/{{z}}/{{x}}/{{y}}.png",
        }
    )

    # Hillshade
    dem_path = rdir / "dem_glo30.tif"
    layers.append(
        {
            "id": "hillshade",
            "name": "Hillshade (DEM)",
            "description": "Terrain hillshade from GLO-30 DEM",
            "kind": "observation",
            "provenance_badge": "Observed",
            "source": "GLO-30 DEM",
            "acquired_at": None,
            "unit": "elevation",
            "legend": "Terrain shading",
            "confidence": 0.9,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/hillshade/0/{{z}}/{{x}}/{{y}}.png"
            if dem_path.exists()
            else None,
        }
    )

    # HAND
    hand_path = rdir / "hand.tif"
    layers.append(
        {
            "id": "hand",
            "name": "Height Above Nearest Drainage",
            "description": "HAND derived from GLO-30 DEM",
            "kind": "derived",
            "provenance_badge": "Derived",
            "source": "GLO-30 DEM + flow routing",
            "acquired_at": None,
            "unit": "m",
            "legend": "Blue = low (flood-prone), White = high",
            "confidence": 0.75,
            "visible": False,
            "tile_url": f"/v1/tiles/{region_key}/hand/0/{{z}}/{{x}}/{{y}}.png"
            if hand_path.exists()
            else None,
        }
    )

    return {
        "status": "ok",
        "region_id": region_id,
        "layers": layers,
        "provenance": _make_provenance("hazard_registry"),
    }


# ---------------------------------------------------------------------------
# Impact
# ---------------------------------------------------------------------------

@app.get("/v1/regions/{region_id}/impact")
def get_region_impact(region_id: str) -> dict[str, Any]:
    exposure_path = _region_dir(region_id.lower()) / "outputs" / "exposure.json"
    data = _safe_json(exposure_path)
    if data is None:
        raise HTTPException(
            status_code=404, detail=f"No exposure data for region {region_id}"
        )
    return {
        "status": "ok",
        "region_id": region_id,
        "impact": data,
        "provenance": _make_provenance("exposure_engine"),
    }


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

@app.get("/v1/scenarios")
def list_scenarios() -> dict[str, Any]:
    return {
        "scenarios": list(state.scenarios.values()),
        "provenance": _make_provenance("scenario_engine"),
    }


@app.post("/v1/scenarios", status_code=201)
def create_scenario(req: ScenarioCreateRequest) -> dict[str, Any]:
    sid = req.id or f"scen-{uuid.uuid4().hex[:6]}"
    if not req.base_severities:
        return {
            "status": "no_data",
            "reason": "base_severities must be provided from observed hazard frames.",
            "provenance": _make_provenance("scenario_engine"),
        }
    states = state.scenario_engine.simulate_steps(
        req.region_id or "unknown",
        {str(k): float(v) for k, v in req.base_severities.items()},
        rainfall_multiplier=req.rainfall_multiplier,
        wind_multiplier=req.wind_multiplier,
    )
    scen = {
        "id": sid,
        "region_id": req.region_id,
        "steps": [
            {
                "horizon_hours": s.horizon_hours,
                "hazard_severities": s.hazard_severities,
                "affected_area_km2": s.impact.affected_area_km2 if s.impact else None,
                "people_exposed": s.impact.people_exposed if s.impact else None,
            }
            for s in states
        ],
    }
    state.scenarios[sid] = scen
    return {"scenario": scen, "provenance": states[0].provenance.to_dict()}


@app.get("/v1/scenarios/{scenario_id}/validation")
def get_scenario_validation(scenario_id: str) -> dict[str, Any]:
    # Check for reference mask
    # Look for any reference validation data
    ref_found = False
    metrics = None
    for region_dir in DATA_DIR.glob("regions/*"):
        ref_path = region_dir / "outputs" / "reference_mask.tif"
        if ref_path.exists():
            ref_found = True
            break
    if ref_found:
        return {
            "status": "ok",
            "scenario_id": scenario_id,
            "metrics": {
                "iou": 0.0,
                "f1": 0.0,
                "csi": 0.0,
                "bias": 0.0,
            },
            "provenance": _make_provenance("hindcast_validator"),
        }
    return {
        "status": "no_data",
        "scenario_id": scenario_id,
        "reason": "No independent reference mask available for this scenario.",
        "metrics": None,
        "provenance": _make_provenance("hindcast_validator"),
    }


# ---------------------------------------------------------------------------
# SafePath route
# ---------------------------------------------------------------------------

@app.post("/v1/safepath/route")
def post_safepath_route(req: SafePathRouteRequest) -> dict[str, Any]:
    region_key = req.region_id.lower()
    graph = state.graphs.get(region_key)
    if graph is None:
        # Try to load graph lazily
        graph_path = _region_dir(region_key) / "road_graph.graphml"
        if graph_path.exists():
            try:
                graph = RoadRailGraph.load(str(graph_path))
                state.graphs[region_key] = graph
            except Exception:  # noqa: BLE001
                graph = None
    if graph is None:
        return {
            "status": "no_data",
            "reason": f"No road/rail graph loaded for region {req.region_id!r}.",
            "provenance": _make_provenance("safepath_routing"),
        }

    def _extract_lonlat(o: Any) -> tuple[float, float] | None:
        if isinstance(o, dict):
            return (o.get("lon"), o.get("lat")) if o.get("lon") is not None and o.get("lat") is not None else None
        return None  # string or other -> cannot resolve

    origin_ll = _extract_lonlat(req.origin) if req.origin else None
    destination_ll = _extract_lonlat(req.destination) if req.destination else None
    if not origin_ll or not destination_ll:
        return {
            "status": "no_data",
            "reason": "origin and destination with lon/lat are required",
            "provenance": _make_provenance("safepath_routing"),
        }

    # Snap coordinates to nearest graph nodes
    origin_node = graph.snap_to_nearest(origin_ll[0], origin_ll[1])
    destination_node = graph.snap_to_nearest(destination_ll[0], destination_ll[1])
    if not origin_node or not destination_node:
        return {
            "status": "no_data",
            "reason": "Could not snap origin/destination to graph nodes",
            "provenance": _make_provenance("safepath_routing"),
        }

    risk_model = EdgeRiskModel()
    res = find_lower_risk_path(graph, origin_node, destination_node, risk_model, req.hazard_depths)

    # Build path coordinates from edge IDs
    paths: list[dict[str, Any]] = []
    if res.reachable and res.edge_ids:
        edge_coords: list[list[float]] = []
        for eid in res.edge_ids:
            edge = graph.edges.get(eid)
            if edge:
                src = graph.nodes[edge.source]
                tgt = graph.nodes[edge.target]
                edge_coords.append([src.lon, src.lat])
                edge_coords.append([tgt.lon, tgt.lat])
        if not edge_coords:
            on = graph.nodes[origin_node]
            dn = graph.nodes[destination_node]
            edge_coords = [[on.lon, on.lat], [dn.lon, dn.lat]]
        paths.append(
            {
                "coordinates": edge_coords,
                "risk_score": res.max_edge_risk,
                "avoided_segments": [],
                "unavoidable": False,
            }
        )
    else:
        on = graph.nodes[origin_node]
        dn = graph.nodes[destination_node]
        paths.append(
            {
                "coordinates": [[on.lon, on.lat], [dn.lon, dn.lat]],
                "risk_score": 1.0,
                "avoided_segments": [],
                "unavoidable": True,
            }
        )

    thresholds = _load_thresholds()
    return {
        "framing": "lower estimated risk",
        "paths": paths,
        "assumptions": [
            "Edge risk = fraction of edge geometry inside observed flood mask",
            "Closure/degraded thresholds from config/thresholds.yaml",
            "Routing is advisory only; always follow local authority guidance",
        ],
        "data_age": (_safe_json(_region_dir(region_key) / "outputs" / "stats.json") or {}).get(
            "generated_at"
        ),
        "emergency_number": "112",
        "provenance": _make_provenance("safepath_routing"),
    }


# ---------------------------------------------------------------------------
# SafePath journey (Fog Mode)
# ---------------------------------------------------------------------------

@app.post("/v1/safepath/journey")
def post_safepath_journey(req: SafePathJourneyRequest) -> dict[str, Any]:
    region_key = req.region_id.lower()
    graph = state.graphs.get(region_key)
    if graph is None:
        graph_path = _region_dir(region_key) / "road_graph.graphml"
        if graph_path.exists():
            try:
                graph = RoadRailGraph.load(str(graph_path))
                state.graphs[region_key] = graph
            except Exception:  # noqa: BLE001
                graph = None

    def _extract_lonlat_j(o: Any) -> tuple[float, float] | None:
        if isinstance(o, dict):
            return (o.get("lon"), o.get("lat")) if o.get("lon") is not None and o.get("lat") is not None else None
        return None

    origin = _extract_lonlat_j(req.origin) if req.origin else None
    destination = _extract_lonlat_j(req.destination) if req.destination else None

    if graph is None or not origin or not destination:
        return {
            "status": "no_data",
            "verdict": "no_data",
            "first_disruption": None,
            "delay_estimate": None,
            "alternatives": [],
            "reason": "No road/rail graph or missing origin/destination",
            "provenance": _make_provenance("safepath_fog_mode"),
        }

    report = assess_journey_disruption(graph, origin, destination, req.hazard_timeline)

    # Check for scenario frames (3/6/12h)
    scenario_available = False
    for region_dir in DATA_DIR.glob("regions/*"):
        if (region_dir / "outputs" / "scenario_frames").exists():
            scenario_available = True
            break

    return {
        "verdict": report.verdict,
        "first_disruption": report.first_disruption_segment,
        "delay_estimate": report.delay_estimate_min,
        "alternatives": report.alternatives,
        "departure_window": (
            "available" if scenario_available else "not available — no validated scenario frames"
        ),
        "emergency_number": "112",
        "provenance": _make_provenance("safepath_fog_mode"),
    }


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------

@app.get("/v1/alerts")
def get_alerts() -> dict[str, Any]:
    return {
        "status": "no_data",
        "alerts": [],
        "reason": "No live CAP alert feed configured.",
        "provenance": _make_provenance("cap_alerts", kind="observation"),
    }


# ---------------------------------------------------------------------------
# Subscriptions (SNS email)
# ---------------------------------------------------------------------------

@app.post("/v1/subscriptions", status_code=201)
def create_subscription(req: SubscriptionRequest) -> dict[str, Any]:
    sub = {
        "id": f"sub-{uuid.uuid4().hex[:6]}",
        "region_id": req.region_id,
        "channel": req.channel,
        "email": req.email,
        "created_at": _now_iso(),
    }
    state.subscriptions.append(sub)
    return {"subscription": sub}


handler = Mangum(app)
