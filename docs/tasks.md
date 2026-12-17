# PRITHVI Master Task Backlog

## Phase 0: Bootstrap — DONE
- **P0-01**: Environment & AWS Safety Check — **DONE** (`env-aws` #6: Python 3.12.14, Node v26.10.0, Docker 29.4.0, gh 2.79.0, coderabbit 0.9.8 verified; `aws`/`cdk`/`gdal`/`rasterio` missing locally).
- **P0-02**: Workspace Scaffolding — **DONE** (`workspace` #7, `verifier` #11: `config/`, 7 `packages/`, `apps/web/`, `infra/`, `tests/`, `scripts/check_no_hardcode.py` verified).
- **P0-03**: Docs & Memory System — **DONE** (`docs-lead` #8, `verifier` #11: `AGENTS.md` and 24 `docs/` files verified, `docs/state.json` valid JSON).

## Phase 1: Core & Config Foundation — DONE
- **P1-01**: Implement `packages/core` config loader & Pydantic schemas for `config/*.yaml` — **DONE** (`workspace` #19, `verifier` #20: `config.py` + `provenance.py` implemented, 9/9 unit tests in `test_core.py` passing).
  - *Acceptance Criteria*: Loads `regions.yaml`, `hazards.yaml`, `data_sources.yaml`, `thresholds.yaml`, `ui.yaml`, `deploy.yaml` with strict validation; unit tests pass.
  - *Dependencies*: Bootstrap
- **P1-02**: Implement structured logging, error hierarchy, and telemetry primitives in `packages/core` — **DONE** (`workspace` #19, `verifier` #20: `logging.py`, `errors.py`, `geo.py` implemented, 9/9 unit tests in `test_core.py` passing).
  - *Acceptance Criteria*: JSON structured logger, custom exception classes, correlation IDs; 100% type-checked with `mypy`.
  - *Dependencies*: P1-01
- **P1-03**: Implement `scripts/check_no_hardcode.py` enforcement — **DONE** (`env-aws` #18, `verifier` #20: `check_no_hardcode.py` + `config/hardcode_allowlist.txt`, 3/3 tests in `test_no_hardcode.py` passing, 0 violations).
  - *Acceptance Criteria*: Scans `packages/` and `apps/` for hardcoded regions, thresholds, or secrets; integrated into CI.
  - *Dependencies*: P1-01

## Phase 2: Data Ingestion (`packages/ingest`) — DONE
- **P2-01**: Implement DEM & terrain raster ingestion (SRTM/Copernicus) — **DONE** (`workspace` #26, `env-aws` #25, `verifier` #27: STAC adapter + probe + 7/7 ingest tests passing).
  - *Acceptance Criteria*: Downloads/reads GeoTIFFs, reprojects to target CRS, computes slope/aspect/TWI; fixture tests pass.
  - *Dependencies*: P1-01
- **P2-02**: Implement weather & precipitation ingestion (ERA5 / IMD / Open-Meteo) — **DONE** (`workspace` #26, `env-aws` #25, `verifier` #27: Open-Meteo & CAP adapters + probes + fixtures passing).
  - *Acceptance Criteria*: Fetches forecast & historical rainfall/wind/temp; normalizes to xarray/parquet; handles API retries.
  - *Dependencies*: P1-01
- **P2-03**: Implement OSM road network & critical infrastructure ingestion — **DONE** (`workspace` #26, `env-aws` #25, `verifier` #27: OSM Overpass adapter + probe + fixtures passing).
  - *Acceptance Criteria*: Extracts road graph, hospitals, shelters, bridges for configured regions; outputs GeoParquet/NetworkX graph.
  - *Dependencies*: P1-01

## Phase 3: Hazard Modeling (`packages/hazards` & `packages/ml`) — DONE
- **P3-01**: Implement flood susceptibility & inundation model — **DONE** (`env-aws` #33, `verifier` #34: `FloodEngine` with SAR/NDWI/MNDWI + ML hook, `test_hazards.py` 4/4 passing).
  - *Acceptance Criteria*: Combines TWI, HAND, and rainfall intensity to output flood depth/probability raster.
  - *Dependencies*: P2-01, P2-02
- **P3-02**: Implement wildfire & extreme weather hazard engines — **DONE** (`env-aws` #33, `verifier` #34: `WildfireEngine` + `ExtremeWeatherEngine` + `HazardRegistry`, `test_hazards.py` 4/4 passing).
  - *Acceptance Criteria*: Computes FWI danger rating, dNBR, and threshold-based weather risk with CAP alert integration.
  - *Dependencies*: P2-01, P2-02
- **P3-03**: Implement Region Builder & ML/calibration hooks — **DONE** (`workspace` #32, `verifier` #34: `RegionBuilder.build()` + 3 diverse regions tested in `test_region_builder.py` 2/2 passing).
  - *Acceptance Criteria*: Trains/loads lightweight gradient-boosted or RF calibration model; exports ONNX/joblib artifact with evaluation metrics.
  - *Dependencies*: P3-01, P3-02

## Phase 4: Digital Twin State (`packages/twin`) — DONE
- **P4-01**: Implement regional Digital Twin state store — **DONE** (`workspace` #39, `verifier` #41: `DigitalTwinState`, `ImpactSummary`, `HindcastValidator`, `test_twin.py` 3/3 passing).
  - *Acceptance Criteria*: Aggregates terrain, infrastructure, and live hazard layers into queryable spatial grid/graph.
  - *Dependencies*: P2-03, P3-01, P3-02
- **P4-02**: Implement scenario simulation & what-if engine — **DONE** (`workspace` #39, `verifier` #41: `ScenarioEngine` 0/3/6/12h scrubber + compare mode, `test_twin.py` 3/3 passing).
  - *Acceptance Criteria*: Perturbs rainfall/river-level inputs and recomputes affected road segments and population exposure.
  - *Dependencies*: P4-01

## Phase 5: SafePath Routing (`packages/safepath`) — DONE
- **P5-01**: Implement hazard-aware edge weighting on road graph — **DONE** (`env-aws` #40, `verifier` #41: `RoadRailGraph` + `EdgeRiskModel` with uncertainty penalty, `test_safepath.py` 3/3 passing).
  - *Acceptance Criteria*: Dynamically penalizes or blocks road edges intersecting flood/hazard polygons above `thresholds.yaml`.
  - *Dependencies*: P2-03, P4-01
- **P5-02**: Implement multi-objective SafePath A*/Dijkstra router & Fog Mode — **DONE** (`env-aws` #40, `verifier` #41: `routing.py` + `fog_mode.py` `JourneyDisruptionReport`, `test_safepath.py` 3/3 passing).
  - *Acceptance Criteria*: Returns safest, fastest, and balanced evacuation routes with turn-by-turn geometry and risk scores.
  - *Dependencies*: P5-01

## Phase 6: Backend API (`packages/api`)
- **P6-01**: Implement FastAPI service with health, regions, and hazard endpoints
  - *Acceptance Criteria*: `/health`, `/v1/regions`, `/v1/hazards/{region}` return validated schemas; OpenAPI spec generated.
  - *Dependencies*: P4-01
- **P6-02**: Implement `/v1/safepath/route` and `/v1/twin/simulate` endpoints
  - *Acceptance Criteria*: Sub-500ms route calculation on fixture graph; integration tests pass.
  - *Dependencies*: P4-02, P5-02

## Phase 7: Frontend Web App (`apps/web`)
- **P7-01**: Scaffold Next.js / React + MapLibre GL JS + Tailwind workspace
  - *Acceptance Criteria*: Strict TypeScript, design system tokens from `docs/design_system.md`, responsive layout.
  - *Dependencies*: Bootstrap
- **P7-02**: Implement 3D/2D Hazard Map & Layer Controls
  - *Acceptance Criteria*: Renders terrain, flood/wildfire/weather overlays, and critical infrastructure markers.
  - *Dependencies*: P6-01, P7-01
- **P7-03**: Implement SafePath Evacuation Router & Scenario Simulator UI
  - *Acceptance Criteria*: Interactive origin/destination selection, route comparison cards, rainfall slider for what-if simulation.
  - *Dependencies*: P6-02, P7-02

## Phase 8: Cloud Infrastructure (`infra/`)
- **P8-01**: Define AWS CDK / Terraform stacks (S3, Lambda/ECS, API Gateway, CloudFront)
  - *Acceptance Criteria*: `cdk synth` succeeds; all resources tagged with `Project=PRITHVI`; budget alerts configured.
  - *Dependencies*: P6-02, P7-03
- **P8-02**: Deploy staging environment & verify smoke tests
  - *Acceptance Criteria*: Live API & web URLs respond 200; E2E Playwright smoke test passes against staging.
  - *Dependencies*: P8-01

## Phase 9: Testing, Security & Hardening
- **P9-01**: Achieve >85% unit/integration test coverage across `packages/`
  - *Acceptance Criteria*: `pytest --cov` passes threshold; no skipped assertions.
  - *Dependencies*: P6-02
- **P9-02**: Security audit & IAM least-privilege review
  - *Acceptance Criteria*: No hardcoded secrets, CORS restricted, IAM policies scoped, `docs/security.md` checklist signed off.
  - *Dependencies*: P8-01

## Phase 10: Demo, Documentation & Launch
- **P10-01**: Finalize `docs/demo_script.md` and record end-to-end walkthrough
  - *Acceptance Criteria*: 3-minute live demo script verified against staging.
  - *Dependencies*: P8-02
## R0..R9 Pre-AWS Real-Data & Full-Stack Build — IN_PROGRESS
- **R0**: Truth Reset, real `pyproject.toml` deps in `.venv`, `scripts/truth_report.py`, and system/STAC probe (Chennai Cyclone Michaung) — **DONE** (`docs-lead` #65, `workspace` #66, `env-aws` #64: `.venv/bin/pytest tests/unit -q` 36 passed; `truth_report.py` ran and reported `TRUTH REPORT: FAIL` honestly; STAC probe found 5 pre-event S1 scenes & 2 GLO-30 DEM tiles)
- **R1**: FastAPI + Mangum + Pydantic v2 API, `StorageBackend` (`LocalStorage`/`S3Storage`), `scripts/dev.sh` — **DONE** (`workspace` #71: `.venv/bin/pytest tests/unit -q` -> `35 passed`)
- **R2**: Real DEM/Sentinel-1/OSM/Open-Meteo data & ML weight downloads (`scripts/fetch_india_data.py`) — **PAUSED_BY_USER** (`env-aws` #72: script created, network download paused by user)
- **R3**: Real raster-based FloodEngine (SAR change detection + TWI/HAND) & Wildfire/Weather engines — **IN_PROGRESS**
- **R4**: `packages/ml` calibration/ensemble model training & artifact export — **IN_PROGRESS** (`env-aws` #87: `Prithvi-EO-V2-300M-TL-Sen1Floods11.pt` 1.2G downloaded to `models/prithvi-eo-2.0-sen1floods11/`; IoU/F1 benchmark pending `torch` in `.venv`)
- **R5**: Real `packages/twin` scenario simulation & `HindcastValidator` on raster masks — **IN_PROGRESS**
- **R6**: Real `packages/safepath` routing & Fog Mode on ingested OSM graph — **IN_PROGRESS**
- **R7**: Real `packages/api` FastAPI/Uvicorn service wired to `data/` & `models/` — **IN_PROGRESS**
- **R8**: Styled `apps/web/` React + MapLibre GL JS + Deck.gl UI matching API contracts — **IN_PROGRESS**
- **R9**: End-to-end `scripts/truth_report.py` (`TRUTH REPORT: PASS`), `pytest`, and Playwright E2E verification — **IN_PROGRESS**
- **AR-01**: Remove all hardcoded responses in `packages/api/src/prithvi_api/app.py`; wire to real `prithvi_ingest`, `prithvi_hazards`, `prithvi_twin`, `prithvi_safepath` calls or return `{"status": "no_data", "reason": ...}` — **DONE** (`workspace` #55, `verifier` #57)
- **AR-02**: Install `react`, `react-dom`, `vite`, `@vitejs/plugin-react`, `maplibre-gl`, `deck.gl`, `typescript`, `@types/react`, `@types/react-dom`, `playwright` in `apps/web/` — **DONE** (`env-aws` #56, `verifier` #57)
- **AR-03**: Fix `RegionBuilder` (`region_builder.py`) to remove `dem_available=True` default, fetch real DEM/OSM/population for any bbox, and write raster/graph files under `data/regions/<id>/` — **DONE** (`workspace` #55, `verifier` #57)
- **AR-04**: Rebuild `packages/hazards` for numpy/rasterio rasters with `config/thresholds.yaml` thresholds and real Sentinel-1 SAR change detection in `FloodEngine`; remove landslide from `config/hazards.yaml` and code — **DONE** (`workspace` #55, `verifier` #57)
- **AR-05**: Remove all hardcoded numbers/verdicts from `apps/web/src/components/` (`ValidationPanel`, `SafePathPanel`, `FogModePanel`, etc.); render API responses or `"No data available"` — **DONE** (`env-aws` #56, `verifier` #57)
- **AR-06**: Extend `scripts/check_no_hardcode.py` to catch numeric magic numbers in `src/` and fake metrics — **DONE** (`workspace` #55, `verifier` #57: 0 violations)
- **AR-07**: Update `tests/unit/` to test real behavior (no hardcoded mock assertions) — **DONE** (`workspace` #55, `verifier` #57: 36/36 unit tests passing)
- **AR-08**: Ensure `npm run dev` / `npm run build` works in `apps/web/` with real MapLibre GL JS + `"Analyse this area"` calling `POST /v1/regions`, and add Playwright E2E test in `tests/e2e/` — **DONE** (`env-aws` #56, `verifier` #57: `npm run build` 0 errors, Playwright E2E passed)
