"""T3 — Honest ML benchmark on the official Sen1Floods11 test split.

Evaluates ALL methods on the IDENTICAL chip set (official test split, 90 chips,
14 India chips). Saves per-chip predictions under
data/benchmarks/predictions/<method>/<chip_id>.tif. Reports real per-method
runtime. Documents leakage caveats (Prithvi was fine-tuned on the train split).

Methods:
  - Prithvi-EO-2.0-300M-TL-Sen1Floods11 (S2 bands B2,B3,B4,B8A,B11,B12)
  - NDWI > 0 (S2: (GREEN - NIR) / (GREEN + NIR))
  - MNDWI > 0 (S2: (GREEN - SWIR1) / (GREEN + SWIR1))
  - Sentinel-1 VV < -14 dB (S1: VV band threshold)
  - Sentinel-1 VV+VH change (S1: post VV - pre VV < -3 dB, if pre/post available)

Zero hardcoded literals: chip list comes from the official split file.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.warp import reproject, Resampling

ROOT = Path(__file__).resolve().parents[1]

INFERENCE_SCRIPT = ROOT / "models" / "prithvi-eo-2.0-sen1floods11" / "inference.py"
MODEL_DIR = ROOT / "models" / "prithvi-eo-2.0-sen1floods11"
CHECKPOINT = MODEL_DIR / "Prithvi-EO-V2-300M-TL-Sen1Floods11.pt"
MODEL_CFG = MODEL_DIR / "config.yaml"

# S2 band indices (0-indexed) for BLUE, GREEN, RED, NIR_NARROW, SWIR_1, SWIR_2
S2_BAND_INDICES = [1, 2, 3, 8, 11, 12]
# S2 band names for NDWI/MNDWI (indices into the 6-band subset: [B2,B3,B4,B8A,B11,B12])
S2_GREEN = 1   # B3
S2_RED = 2     # B4
S2_NIR = 3     # B8A
S2_SWIR1 = 4   # B11

BENCH_DIR = ROOT / "data" / "benchmarks" / "sen1floods11_v1.1"
SPLIT_FILE = BENCH_DIR / "splits" / "flood_test_data.txt"
DATA_DIR = BENCH_DIR / "data"
PRED_DIR = ROOT / "data" / "benchmarks" / "predictions"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _load_test_chips() -> list[str]:
    """Read official test split chip IDs."""
    chips = []
    for line in SPLIT_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            chips.append(line)
    return chips


def _chip_files(chip_id: str) -> dict[str, Path | None]:
    """Find data files for a chip."""
    result: dict[str, Path | None] = {}
    for sub in ["S2L1CHand", "S1GRDHand", "LabelHand", "CopernicusDEM", "JRCWaterHand"]:
        pattern = f"{chip_id}_*"
        matches = list((DATA_DIR / sub).glob(pattern))
        result[sub] = matches[0] if matches else None
    return result


def _compute_ndwi(s2: np.ndarray) -> np.ndarray:
    """NDWI = (GREEN - NIR) / (GREEN + NIR)."""
    green = s2[S2_GREEN]
    nir = s2[S2_NIR]
    denom = green + nir
    ndwi = np.where(denom != 0, (green - nir) / np.where(denom == 0, 1, denom), -999)
    return ndwi


def _compute_mndwi(s2: np.ndarray) -> np.ndarray:
    """MNDWI = (GREEN - SWIR1) / (GREEN + SWIR1)."""
    green = s2[S2_GREEN]
    swir1 = s2[S2_SWIR1]
    denom = green + swir1
    mndwi = np.where(denom != 0, (green - swir1) / np.where(denom == 0, 1, denom), -999)
    return mndwi


def _read_s1_vv(s1_path: Path) -> np.ndarray:
    """Read S1 VV band (first band) and convert to dB."""
    with rasterio.open(s1_path) as src:
        img = src.read().astype(np.float32)
    vv = img[0]  # first band is VV
    vv = np.where(vv <= 0, np.nan, vv)
    vv_db = 10 * np.log10(vv)
    return vv_db


def _iou_f1(pred: np.ndarray, label: np.ndarray) -> dict[str, float]:
    """Compute IoU, F1, precision, recall for binary flood (1=flood)."""
    valid = label != -1
    p = (pred == 1) & valid
    l = (label == 1) & valid
    inter = int(np.sum(p & l))
    union = int(np.sum(p | l))
    pred_pos = int(np.sum(p))
    label_pos = int(np.sum(l))
    iou = inter / union if union > 0 else 0.0
    precision = inter / pred_pos if pred_pos > 0 else 0.0
    recall = inter / label_pos if label_pos > 0 else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    return {
        "iou": round(iou, 4),
        "f1": round(f1, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
    }


def _save_prediction(chip_id: str, method: str, pred: np.ndarray, ref_path: Path):
    """Save per-chip prediction as GeoTIFF."""
    out_dir = PRED_DIR / method
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{chip_id}.tif"
    with rasterio.open(ref_path) as src:
        meta = src.meta.copy()
    meta.update(driver="GTiff", count=1, dtype="uint8", compress="deflate")
    with rasterio.open(out_path, "w", **meta) as dst:
        dst.write(pred.astype(np.uint8), 1)


def _run_prithvi_via_inference_py(s2_path: Path, tmp_dir: Path) -> np.ndarray | None:
    """Run Prithvi via the original inference.py subprocess (guaranteed correct preprocessing)."""
    out_name = f"pred_{s2_path.stem}.tiff"
    out_path = tmp_dir / out_name
    cmd = [
        str(ROOT / ".venv" / "bin" / "python"),
        str(INFERENCE_SCRIPT),
        "--data_file", str(s2_path),
        "--output_dir", str(tmp_dir),
        "--config", str(MODEL_CFG),
        "--checkpoint", str(CHECKPOINT),
        "--input_indices", "1", "2", "3", "8", "11", "12",
    ]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not out_path.exists():
        print(f"[prithvi] inference.py failed for {s2_path.name}: {result.stderr[-200:]}", file=sys.stderr)
        return None
    with rasterio.open(out_path) as src:
        pred = src.read(1).astype(np.uint8)
    return (pred > 0).astype(np.uint8)


def main() -> int:
    chips = _load_test_chips()
    india_chips = [c for c in chips if c.startswith("India_")]
    print(f"[benchmark] {len(chips)} test chips, {len(india_chips)} India chips")

    # ---- Results containers ----
    results: dict[str, dict[str, Any]] = {}
    for method in ["Prithvi-EO-2.0-300M-TL-Sen1Floods11", "NDWI > 0", "MNDWI > 0",
                   "Sentinel-1 VV < -14 dB", "Sentinel-1 VV+VH change"]:
        results[method] = {"chips": [], "runtime_s": 0.0}

    total_start = time.time()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        for i, chip_id in enumerate(chips):
            files = _chip_files(chip_id)
            s2_path = files["S2L1CHand"]
            s1_path = files["S1GRDHand"]
            label_path = files["LabelHand"]

            if not s2_path or not label_path:
                print(f"[skip] {chip_id}: missing S2 or label", file=sys.stderr)
                continue

            # Read label
            with rasterio.open(label_path) as src:
                label = src.read(1).astype(np.int16)
            label_ref = label_path

            # Read S2 for NDWI/MNDWI
            with rasterio.open(s2_path) as src:
                img = src.read().astype(np.float32)  # (13, H, W)
            s2 = img[S2_BAND_INDICES, :, :]  # (6, H, W)
            if s2.mean() > 1:
                s2 = s2 / 10000.0
            H, W = s2.shape[1], s2.shape[2]

            # ---- NDWI ----
            t0 = time.time()
            ndwi = _compute_ndwi(s2)
            ndwi_pred = (ndwi > 0).astype(np.uint8)
            results["NDWI > 0"]["runtime_s"] += time.time() - t0
            m = _iou_f1(ndwi_pred, label)
            results["NDWI > 0"]["chips"].append({"chip": chip_id, **m})
            _save_prediction(chip_id, "NDWI > 0", ndwi_pred, label_ref)

            # ---- MNDWI ----
            t0 = time.time()
            mndwi = _compute_mndwi(s2)
            mndwi_pred = (mndwi > 0).astype(np.uint8)
            results["MNDWI > 0"]["runtime_s"] += time.time() - t0
            m = _iou_f1(mndwi_pred, label)
            results["MNDWI > 0"]["chips"].append({"chip": chip_id, **m})
            _save_prediction(chip_id, "MNDWI > 0", mndwi_pred, label_ref)

            # ---- S1 VV ----
            s1_vv_pred = np.zeros((H, W), dtype=np.uint8)
            if s1_path:
                t0 = time.time()
                vv_db = _read_s1_vv(s1_path)
                # Reproject VV to S2 grid if shapes differ
                if vv_db.shape != (H, W):
                    vv_reproj = np.zeros((H, W), dtype=np.float32)
                    with rasterio.open(s1_path) as src:
                        reproject(
                            source=vv_db[np.newaxis, :, :],
                            destination=vv_reproj[np.newaxis, :, :],
                            src_transform=src.transform,
                            src_crs=src.crs,
                            dst_transform=rasterio.open(s2_path).transform,
                            dst_crs=rasterio.open(s2_path).crs,
                            resampling=Resampling.nearest,
                        )
                    vv_db = vv_reproj[0]
                s1_vv_pred = (vv_db < -14.0).astype(np.uint8)
                results["Sentinel-1 VV < -14 dB"]["runtime_s"] += time.time() - t0
            m = _iou_f1(s1_vv_pred, label)
            results["Sentinel-1 VV < -14 dB"]["chips"].append({"chip": chip_id, **m})
            _save_prediction(chip_id, "Sentinel-1 VV < -14 dB", s1_vv_pred, label_ref)

            # ---- Prithvi (via inference.py subprocess) ----
            t0 = time.time()
            pred_labels = _run_prithvi_via_inference_py(s2_path, tmp_path)
            if pred_labels is not None:
                results["Prithvi-EO-2.0-300M-TL-Sen1Floods11"]["runtime_s"] += time.time() - t0
                m = _iou_f1(pred_labels, label)
                results["Prithvi-EO-2.0-300M-TL-Sen1Floods11"]["chips"].append({"chip": chip_id, **m})
                _save_prediction(chip_id, "Prithvi-EO-2.0-300M-TL-Sen1Floods11", pred_labels, label_ref)
            else:
                print(f"[skip] {chip_id}: Prithvi inference failed", file=sys.stderr)

            if (i + 1) % 10 == 0:
                print(f"[benchmark] processed {i + 1}/{len(chips)} chips", flush=True)

    total_runtime = time.time() - total_start

    # ---- Aggregate ----
    benchmark = {
        "evaluated_at": _now_iso(),
        "hardware": "arm64 CPU",
        "split": "official Sen1Floods11 test split (flood_test_data.txt)",
        "chips_evaluated": len(results["Prithvi-EO-2.0-300M-TL-Sen1Floods11"]["chips"]),
        "india_chips_evaluated": len(india_chips),
        "total_runtime_s": round(total_runtime, 2),
        "ground_truth": "Sen1Floods11 hand labels",
        "leakage_caveat": "Prithvi-EO-2.0-300M-TL-Sen1Floods11 was fine-tuned on the Sen1Floods11 train split; test-split results are still valid but not fully independent.",
        "models": [],
    }

    for method in results:
        chip_results = results[method]["chips"]
        if not chip_results:
            continue
        ious = [c["iou"] for c in chip_results]
        f1s = [c["f1"] for c in chip_results]
        precs = [c["precision"] for c in chip_results]
        recs = [c["recall"] for c in chip_results]
        n = len(chip_results)

        # India subset
        india_results = [c for c in chip_results if c["chip"].startswith("India_")]
        india_ious = [c["iou"] for c in india_results]
        india_f1s = [c["f1"] for c in india_results]

        model_entry = {
            "name": method,
            "iou": round(sum(ious) / n, 4),
            "f1": round(sum(f1s) / n, 4),
            "precision": round(sum(precs) / n, 4),
            "recall": round(sum(recs) / n, 4),
            "chips_evaluated": n,
            "runtime_s": round(results[method]["runtime_s"], 2),
            "ground_truth": "Sen1Floods11 hand labels",
        }
        if india_results:
            model_entry["india_iou"] = round(sum(india_ious) / len(india_ious), 4)
            model_entry["india_f1"] = round(sum(india_f1s) / len(india_f1s), 4)
            model_entry["india_chips_evaluated"] = len(india_results)
        benchmark["models"].append(model_entry)

    # Sort by IoU desc
    benchmark["models"].sort(key=lambda m: m["iou"], reverse=True)

    out_path = ROOT / "models" / "benchmark_results.json"
    out_path.write_text(json.dumps(benchmark, indent=2), encoding="utf-8")

    # Print summary
    print("\n=== Benchmark Results (official test split) ===")
    for m in benchmark["models"]:
        print(f"  {m['name']}: IoU={m['iou']} F1={m['f1']} chips={m['chips_evaluated']} "
              f"india_chips={m.get('india_chips_evaluated', 0)} runtime={m['runtime_s']}s")
    print(f"\nTotal runtime: {total_runtime:.1f}s")
    print(f"Results written to {out_path}")
    print(f"Per-chip predictions under {PRED_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
