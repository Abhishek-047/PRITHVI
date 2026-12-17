# Product Requirements Document (PRD) — PRITHVI

## 1. Vision
PRITHVI is a planetary-resilience digital twin and hazard-aware evacuation routing platform. It ingests terrain, weather, and infrastructure data to forecast flood and landslide risks and compute safe evacuation routes in real time.

## 2. Target Users
- Disaster response coordinators & municipal emergency planners
- First responders & field rescue teams
- Residents in hazard-prone regions seeking safe evacuation routes

## 3. Core Capabilities
1. **Multi-Hazard Susceptibility Mapping**: Flood (SAR/NDWI/MNDWI + rainfall), Wildfire (FWI + dNBR), and Extreme Weather (thresholds + CAP alerts).
2. **Regional Digital Twin**: Live spatial state of terrain, road networks, hospitals, and shelters.
3. **What-If Scenario Simulation**: Interactive rainfall/wind perturbation to preview infrastructure exposure.
4. **SafePath Routing**: Multi-objective evacuation routing (lower estimated risk) avoiding flooded or disrupted segments.

## 4. Non-Functional Requirements
- Config-driven regions, thresholds, and data sources (zero hardcoded values).
- Sub-500ms API response for route computation on regional graphs.
- Strict type safety (`mypy` for Python, `tsc --strict` for TypeScript).
