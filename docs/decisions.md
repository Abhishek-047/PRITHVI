# Architecture Decision Records (ADR)

## ADR-001: Config-Driven Monorepo
- **Status**: Accepted
- **Context**: Hardcoding regions, thresholds, or data source URLs makes multi-region scaling brittle.
- **Decision**: Centralize all regional bounds, hazard thresholds, and UI/deploy settings in `config/*.yaml`, validated by `packages/core` Pydantic models and enforced by `scripts/check_no_hardcode.py`.
- **Consequences**: Adding a new region requires only a YAML entry and data ingestion run.

## ADR-002: Python Backend + TypeScript Frontend
- **Status**: Accepted
- **Context**: Geospatial/ML ecosystem (rasterio, xarray, geopandas, networkx, FastAPI) is strongest in Python; interactive WebGL mapping (MapLibre GL JS) is strongest in TypeScript/React.
- **Decision**: Use Python 3.12 workspace (`packages/*`) and Node/TypeScript workspace (`apps/web`).

## ADR-003: Flagship Flood Event Selection (`ASSAM_2022`)
- **Status**: Accepted
- **Context**: `CHENNAI_2023` (Cyclone Michaung, `2023-12-04`..`2023-12-11`, bbox `[80.05, 12.85, 80.35, 13.25]`) returned 0 post-event `sentinel-1-rtc` scenes on Microsoft Planetary Computer STAC.
- **Decision**: Select `ASSAM_2022` (`[92.5, 26.0, 93.2, 26.6]`) as the flagship flood hindcast event (with `KERALA_2018` as secondary), both having verified pre- and post-event `sentinel-1-rtc` scenes.
- **Consequences**: `config/events.yaml` stores all event bboxes and STAC scene IDs with zero hardcoded literals in code.
