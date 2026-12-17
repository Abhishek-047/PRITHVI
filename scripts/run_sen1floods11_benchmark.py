"""Evaluate flood segmentation methods on Sen1Floods11 v1.1 hand-labelled test chips."""

from __future__ import annotations

import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]


def _metrics(pred: np.ndarray, label: np.ndarray) -> tuple[int, int, int]:
    valid = label >= 0
    p = pred[valid].astype(bool)
    r = (label[valid] == 1)
    tp = int(np.sum(p & r))
    fp = int(np.sum(p & ~r))
    fn = int(np.sum(~p & r))
    return tp, fp, fn


def _summarize(tp: int, fp: int, fn: int) -> dict[str, float]:
    iou = tp / max(tp + fp + fn, 1)
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = (2 * prec * rec) / max(prec + rec, 1e-9)
    return {
        "iou": round(iou, 4),
        "f1": round(f1, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
    }


def main() -> int:
    base = ROOT / "data" / "benchmarks" / "sen1floods11_v1.1" / "data"
    s2_dir = base / "S2L1CHand"
    s1_dir = base / "S1GRDHand"
    lbl_dir = base / "LabelHand"

    india_lbls = sorted(lbl_dir.glob("India_*_LabelHand.tif"))[:5]
    other_lbls = [p for p in sorted(lbl_dir.glob("*_LabelHand.tif")) if not p.name.startswith("India_")][:15]
    lbl_files = india_lbls + other_lbls
    t0 = time.perf_counter()

    acc = {
        "NDWI > 0.0": {"tp": 0, "fp": 0, "fn": 0, "itp": 0, "ifp": 0, "ifn": 0, "n": 0, "in": 0},
        "MNDWI > 0.0": {"tp": 0, "fp": 0, "fn": 0, "itp": 0, "ifp": 0, "ifn": 0, "n": 0, "in": 0},
        "Sentinel-1 VV < -14 dB": {"tp": 0, "fp": 0, "fn": 0, "itp": 0, "ifp": 0, "ifn": 0, "n": 0, "in": 0},
    }

    for lp in lbl_files:
        stem = lp.name.replace("_LabelHand.tif", "")
        is_india = stem.startswith("India_")
        with rasterio.open(lp) as lsrc:
            lbl = lsrc.read(1)

        s2p = s2_dir / f"{stem}_S2Hand.tif"
        if not s2p.exists():
            s2p = s2_dir / f"{stem}_S2L1CHand.tif"
        if s2p.exists():
            with rasterio.open(s2p) as s2src:
                # Sen1Floods11 S2Hand: B3(Green)=3, B8(NIR)=8, B11(SWIR1)=12
                green = s2src.read(3).astype(np.float32)
                nir = s2src.read(8).astype(np.float32)
                swir1 = s2src.read(12).astype(np.float32)
            ndwi = (green - nir) / np.maximum(green + nir, 1e-6)
            mndwi = (green - swir1) / np.maximum(green + swir1, 1e-6)
            for name, pred in [("NDWI > 0.0", ndwi > 0.0), ("MNDWI > 0.0", mndwi > 0.0)]:
                tp, fp, fn = _metrics(pred, lbl)
                acc[name]["tp"] += tp
                acc[name]["fp"] += fp
                acc[name]["fn"] += fn
                acc[name]["n"] += 1
                if is_india:
                    acc[name]["itp"] += tp
                    acc[name]["ifp"] += fp
                    acc[name]["ifn"] += fn
                    acc[name]["in"] += 1

        s1p = s1_dir / f"{stem}_S1Hand.tif"
        if not s1p.exists():
            s1p = s1_dir / f"{stem}_S1GRDHand.tif"
        if s1p.exists():
            with rasterio.open(s1p) as s1src:
                vv_db = s1src.read(1).astype(np.float32)
            tp, fp, fn = _metrics(vv_db < -14.0, lbl)
            acc["Sentinel-1 VV < -14 dB"]["tp"] += tp
            acc["Sentinel-1 VV < -14 dB"]["fp"] += fp
            acc["Sentinel-1 VV < -14 dB"]["fn"] += fn
            acc["Sentinel-1 VV < -14 dB"]["n"] += 1
            if is_india:
                acc["Sentinel-1 VV < -14 dB"]["itp"] += tp
                acc["Sentinel-1 VV < -14 dB"]["ifp"] += fp
                acc["Sentinel-1 VV < -14 dB"]["ifn"] += fn
                acc["Sentinel-1 VV < -14 dB"]["in"] += 1

    runtime_s = round(time.perf_counter() - t0, 3)
    models_out = []
    for name, d in acc.items():
        g = _summarize(d["tp"], d["fp"], d["fn"])
        ind = _summarize(d["itp"], d["ifp"], d["ifn"])
        models_out.append(
            {
                "name": name,
                **g,
                "india_iou": ind["iou"],
                "india_f1": ind["f1"],
                "chips_evaluated": d["n"],
                "india_chips_evaluated": d["in"],
                "ground_truth": "Sen1Floods11 hand labels",
            }
        )

    results = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "hardware": f"{platform.machine()} CPU",
        "runtime_s": runtime_s,
        "ground_truth": "Sen1Floods11 hand labels",
        "models": models_out,
    }
    (ROOT / "models" / "benchmark_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
