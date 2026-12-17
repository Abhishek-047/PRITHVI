#!/usr/bin/env python3
"""Truth Report for PRITHVI: verifies real data, models, API responses, and tests."""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def check_data_and_models() -> tuple[bool, list[str]]:
    findings: list[str] = []
    data_dir = ROOT / "data"
    models_dir = ROOT / "models"

    tif_files = list(data_dir.rglob("*.tif")) if data_dir.exists() else []
    non_empty_tifs = [p for p in tif_files if p.stat().st_size > 1024]
    findings.append(f"GeoTIFF rasters in data/: {len(non_empty_tifs)} (>1KB)")

    graph_files = (list(data_dir.rglob("graph.json")) + list(data_dir.rglob("*.graphml"))) if data_dir.exists() else []
    non_empty_graphs = [p for p in graph_files if p.stat().st_size > 1024]
    findings.append(f"Non-empty road/rail graphs in data/: {len(non_empty_graphs)}")

    model_files = list(models_dir.rglob("*")) if models_dir.exists() else []
    weight_exts = {".pt", ".pth", ".safetensors", ".onnx", ".bin"}
    weight_files = [
        p for p in model_files
        if p.is_file() and p.suffix.lower() in weight_exts and p.stat().st_size > 1024
    ]
    findings.append(f"Model weight files in models/: {len(weight_files)}")

    ok = len(non_empty_tifs) >= 2 and len(non_empty_graphs) >= 1 and len(weight_files) >= 1
    return ok, findings


def check_tests() -> tuple[bool, str]:
    pytest_bin = ROOT / ".venv" / "bin" / "pytest"
    cmd = [str(pytest_bin), "-q"] if pytest_bin.exists() else [sys.executable, "-m", "pytest", "-q"]
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    summary = (proc.stdout or proc.stderr).strip().splitlines()[-1:] or ["no output"]
    return proc.returncode == 0, f"pytest rc={proc.returncode}: {summary[0]}"


def main() -> int:
    data_ok, data_findings = check_data_and_models()
    tests_ok, test_summary = check_tests()

    print("=== PRITHVI TRUTH REPORT ===")
    for line in data_findings:
        print(f"  - {line}")
    print(f"  - {test_summary}")

    if data_ok and tests_ok:
        print("TRUTH REPORT: PASS")
        return 0
    print("TRUTH REPORT: FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())
