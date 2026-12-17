# System Architecture — PRITHVI

## Monorepo Layout
- `config/`: YAML configuration (`regions.yaml`, `hazards.yaml`, `data_sources.yaml`, `thresholds.yaml`, `ui.yaml`, `deploy.yaml`)
- `packages/core`: Config loader, Pydantic schemas, structured logging, exceptions
- `packages/ingest`: DEM, weather/precipitation, and OSM road/infrastructure ingestion
- `packages/hazards`: Physical/empirical flood and landslide susceptibility models
- `packages/ml`: ML calibration & ensemble scoring
- `packages/twin`: Regional Digital Twin state store & what-if scenario engine
- `packages/safepath`: Hazard-aware graph weighting & A*/Dijkstra evacuation router
- `packages/api`: FastAPI REST service
- `apps/web`: Next.js + MapLibre GL JS + Tailwind CSS frontend
- `infra/`: AWS CDK / Terraform infrastructure-as-code

## Data Flow
1. `ingest` fetches DEM, weather, and OSM data -> stores normalized GeoTIFF/GeoParquet.
2. `hazards` + `ml` compute flood & landslide risk rasters.
3. `twin` fuses terrain, infrastructure, and hazard layers into a queryable spatial state.
4. `safepath` weights the road graph using `twin` hazard layers and computes routes.
5. `api` exposes REST endpoints consumed by `apps/web`.
