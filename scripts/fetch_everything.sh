#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "=== PRITHVI: Fetching all network-dependent data & benchmarks (T2) ==="

# 1. Fetch ASSAM_2022 & KERALA_2018 base data (S1, DEM, JRC, WorldCover, WorldPop, Overture, districts, OSM, weather)
.venv/bin/python scripts/fetch_region_data.py --event ASSAM_2022
.venv/bin/python scripts/fetch_region_data.py --event KERALA_2018

# 2. Download Sen1Floods11 labelled benchmark dataset
mkdir -p data/benchmarks
if [ ! -f data/benchmarks/sen1floods11_v1_1.tar.gz ]; then
  if command -v hf >/dev/null 2>&1; then
    hf download blumenstiel/Sen1Floods11 sen1floods11_v1_1.tar.gz --repo-type dataset --local-dir data/benchmarks
  else
    .venv/bin/python -c "from huggingface_hub import hf_hub_download; hf_hub_download('blumenstiel/Sen1Floods11', 'sen1floods11_v1_1.tar.gz', repo_type='dataset', local_dir='data/benchmarks')"
  fi
fi

if [ -f data/benchmarks/sen1floods11_v1_1.tar.gz ] && [ ! -d data/benchmarks/sen1floods11_v1.1 ]; then
  tar -xzf data/benchmarks/sen1floods11_v1_1.tar.gz -C data/benchmarks
fi

echo "=== Downloaded sizes ==="
ls -lh data/regions/assam_2022/ 2>/dev/null || true
ls -lh data/regions/kerala_2018/ 2>/dev/null || true
ls -lh data/benchmarks/ 2>/dev/null || true

echo "=== Data source probes ==="
cat docs/data_sources.md 2>/dev/null || true
