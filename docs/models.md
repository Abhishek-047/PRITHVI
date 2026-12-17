# ML & Calibration Models

## Downloaded Foundation Model
- **Model**: `ibm-nasa-geospatial/Prithvi-EO-2.0-300M-TL-Sen1Floods11` (Apache-2.0)
- **Local Path**: `models/prithvi-eo-2.0-sen1floods11/`
  - `Prithvi-EO-V2-300M-TL-Sen1Floods11.pt` (1.2G)
  - `inference.py` (10K), `config.json` (3.3K), `config.yaml` (3.6K)
  - `examples/`: `India_900498_S2Hand.tif` (2,151,620 B), `Spain_7370579_S2Hand.tif` (2,320,690 B), `USA_430764_S2Hand.tif` (2,199,014 B)

## Benchmark Status
- **IoU / F1**: *Pending* — `torch` is not installed in `.venv`, so `Prithvi-EO-V2-300M-TL-Sen1Floods11.pt` inference vs Sentinel-1 SAR thresholding benchmark has not been run yet.
