# Hazard Modeling Methods

## 1. Flood Susceptibility & Inundation
- **Terrain Indices**: Topographic Wetness Index (TWI) and Height Above Nearest Drainage (HAND) derived from 30m DEM.
- **Dynamic Trigger**: Rainfall intensity (mm/hr) and 24h accumulation from weather ingestion.
- **Output**: Normalized flood susceptibility `[0.0, 1.0]` and estimated inundation depth (m).

## 2. Landslide Susceptibility
- **Terrain Factors**: Slope angle, aspect, profile/plan curvature.
- **Dynamic Trigger**: Antecedent rainfall (24h, 72h) and soil moisture proxy.
- **Output**: Landslide susceptibility `[0.0, 1.0]` mapped to risk tiers defined in `config/thresholds.yaml`.
