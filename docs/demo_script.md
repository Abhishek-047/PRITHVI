# Demo Script (<= 3:00 Walkthrough)

1. **0:00–0:35 — Problem & Region Selection**: Open PRITHVI Command Centre (`apps/web`), click **Analyse this area** or select `ASSAM_2022` (`config/events.yaml`), showing MapLibre GL JS basemap, auto-selected UTM CRS, and live Source Health pill.
2. **0:35–1:15 — Multi-Hazard Digital Twin**: Toggle Flood (Sentinel-1 SAR change detection, `512.5562 km2` / `513 km2` flooded area), Wildfire (FWI/dNBR), and Extreme Weather overlays with provenance badges.
3. **1:15–1:55 — What-If Scenario & Validation**: Scrub `0 / 3 / 6 / 12 h` timeline dock, inspect `ImpactSummary` (`en-IN` formatting) and `ValidationPanel` (`Sen1Floods11` hand-labelled IoU/F1).
4. **1:55–2:30 — SafePath & Fog Mode**: Pick origin and nearest reachable facility; compare routes by **lower estimated risk** (with `112` emergency number) and `JourneyDisruptionReport`.
5. **2:30–3:00 — AWS Console Shots**:
   - AWS CloudFormation / CDK Stacks (`prithvi-budgets`, `prithvi-data`, `prithvi-api`, `prithvi-web`, `prithvi-observability`)
   - AWS Lambda + API Gateway (`/v1/health` & `/v1/regions`)
   - S3 Data Bucket (`data/regions/`) & CloudWatch Logs / Budgets Alert
