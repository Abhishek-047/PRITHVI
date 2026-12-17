# Project Writeup — PRITHVI

## Summary
PRITHVI (Planetary Resilience & Intelligent Terrain-Hazard Visualization & Intervention) is an end-to-end geospatial digital twin and hazard-aware evacuation routing platform.

## Key Innovations
- **Config-Driven Multi-Region Architecture**: Zero hardcoded regions, URLs, or thresholds (`scripts/check_no_hardcode.py` enforced, 0 violations). Verified across 3 diverse regions (South Asia, Europe, North America) with zero code changes.
- **Multi-Hazard Digital Twin**: `FloodEngine` (SAR/NDWI/MNDWI), `WildfireEngine` (Canadian FWI + dNBR + elliptical spread), `ExtremeWeatherEngine` (thresholds + CAP alerts), and `ScenarioEngine` (0/3/6/12h scrubber + `HindcastValidator`).
- **SafePath & Fog Mode**: `RoadRailGraph` + `EdgeRiskModel` with explicit missing-data uncertainty penalties, framing routes as "lower estimated risk" (never "safe"), plus `JourneyDisruptionReport` for road/rail commuters.

## Current Verification & Limitations
- **Verified**: 31/31 unit tests passing via `python3.12 -m unittest discover -s tests/unit -v`.
- **Limitations**: Local environment lacks `aws` CLI, `cdk`, `gdal`, `rasterio`, `ruff`, `mypy`, `pytest`, and `playwright`; live AWS deployment and raster/browser tests are pending those tools.
