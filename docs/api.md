# REST API Specification (`packages/api`)

Base URL: `/v1`

## Endpoints
- `GET /health` — Service health, version, and loaded config status.
- `GET /v1/regions` — List configured regions from `config/regions.yaml`.
- `GET /v1/hazards/{region}` — Current flood & landslide hazard summary and tile/GeoJSON metadata.
- `POST /v1/twin/simulate` — Run what-if scenario with perturbed rainfall/river parameters.
- `POST /v1/safepath/route` — Compute `safest`, `fastest`, and `balanced` evacuation routes between origin and destination (or nearest shelter).
