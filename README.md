# PRITHVI — Planetary Resilience & Intelligent Terrain-Hazard Visualization & Intervention

PRITHVI is a config-driven, multi-region geospatial digital twin and hazard-aware evacuation routing platform.

## Architecture
- `config/`: YAML configuration (`regions.yaml`, `hazards.yaml`, `data_sources.yaml`, `thresholds.yaml`, `ui.yaml`, `deploy.yaml`, `hardcode_allowlist.txt`).
- `packages/core`: Typed config loader, `Provenance` envelope, structured JSON logging, error hierarchy, WGS84/UTM/polar geo utilities.
- `packages/ingest`: `DataSourceRegistry`, `BaseAdapter` (retry/backoff, `CircuitBreaker`, `SourceHealth`), Open-Meteo/STAC/OSM/CAP adapters, and `RegionBuilder`.
- `packages/hazards`: `HazardEngine` ABC, `HazardRegistry`, `FloodEngine`, `WildfireEngine`, `ExtremeWeatherEngine`.
- `packages/twin`: `DigitalTwinState`, `ScenarioEngine` (0/3/6/12h scrubber, compare mode), `ImpactSummary`, `HindcastValidator` (IoU, F1, CSI, bias).
- `packages/safepath`: `RoadRailGraph`, `EdgeRiskModel` (with explicit missing-data uncertainty penalty), `routing.py` ("lower estimated risk" framing), `fog_mode.py` (`JourneyDisruptionReport`).
- `packages/api` & `apps/web`: REST API and React/MapLibre frontend (Phase 7 & 8 in progress).
- `infra/`: AWS CDK skeleton (`app.py`, `stacks/{budgets,data,api,web,observability}.py`).

## Verification & Current Status
- **Assam 2022 Flooded Area**: `512.5562 km2` (rounded `513 km2`)
- **People Exposed**: *pending `@workspace` raster impact run*
- **Prithvi-EO-2.0-300M-TL-Sen1Floods11 IoU**: *pending `@workspace` Sen1Floods11 benchmark (`models/benchmark_results.json`)*
- **Unit Tests**: `.venv/bin/pytest tests/unit -q` — **39 passed**
- **Hardcode Check**: `.venv/bin/python scripts/check_no_hardcode.py` — **0 violations**
- **Frontend Build & E2E**: `npm run build` (0 errors), `tests/e2e/test_no_hardcoded_panels.mjs` passed.
- **Known Limitations / Blockers**: `aws` CLI and `cdk` are not installed in the local environment; AWS deployment is blocked until `aws` CLI and credentials are configured.

See `AGENTS.md` and `docs/README.md` for full documentation.
