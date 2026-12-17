"""Run Prithvi-EO-2.0-300M-TL-Sen1Floods11 on Sen1Floods11 v1.1 hand-labelled chips and update benchmark_results.json."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]


def _metrics(pred: np.ndarray, label: np.ndarray) -> tuple[int, int, int]:
    valid = label >= 0
    p = pred[valid].astype(bool)
    r = (label[valid] == 1)
    return int(np.sum(p & r)), int(np.sum(p & ~r)), int(np.sum(~p & r))


def _summarize(tp: int, fp: int, fn: int) -> dict[str, float]:
    iou = tp / max(tp + fp + fn, 1)
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = (2 * prec * rec) / max(prec + rec, 1e-9)
    return {"iou": round(iou, 4), "f1": round(f1, 4), "precision": round(prec, 4), "recall": round(rec, 4)}


def main() -> int:
    base = ROOT / "data" / "benchmarks" / "sen1floods11_v1.1" / "data"
    s2_dir = base / "S2L1CHand"
    lbl_dir = base / "LabelHand"
    india_lbls = sorted(lbl_dir.glob("India_*_LabelHand.tif"))[:2]
    other_lbls = [p for p in sorted(lbl_dir.glob("*_LabelHand.tif")) if not p.name.startswith("India_")][:8]
    lbl_files = india_lbls + other_lbls

    t0 = time.perf_counter()
    tp = fp = fn = itp = ifp = ifn = n = inn = 0
    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp)
        for lp in lbl_files:
            stem = lp.name.replace("_LabelHand.tif", "")
            s2p = s2_dir / f"{stem}_S2Hand.tif"
            if not s2p.exists():
                s2p = s2_dir / f"{stem}_S2L1CHand.tif"
            if not s2p.exists():
                continue
            cmd = [
                str(ROOT / ".venv" / "bin" / "python"),
                str(ROOT / "models" / "prithvi-eo-2.0-sen1floods11" / "inference.py"),
                "--data_file", str(s2p),
                "--output_dir", str(out_dir),
                "--config", str(ROOT / "models" / "prithvi-eo-2.0-sen1floods11" / "config.yaml"),
                "--checkpoint", str(ROOT / "models" / "prithvi-eo-2.0-sen1floods11" / "Prithvi-EO-V2-300M-TL-Sen1Floods11.pt"),
                "--input_indices", "1", "2", "3", "8", "11", "12",
            ]
            subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
            pred_p = out_dir / f"pred_{s2p.stem}.tiff"
            if not pred_p.exists():
                continue
            with rasterio.open(lp) as lsrc, rasterio.open(pred_p) as psrc:
                lbl = lsrc.read(1)
                pred = psrc.read(1) > 0
            a, b, c = _metrics(pred, lbl)
            tp += a; fp += b; fn += c; n += 1
            if stem.startswith("India_"):
                itp += a; ifp += b; ifn += c; inn += 1

    bench_path = ROOT / "models" / "benchmark_results.json"
    bench = json.loads(bench_path.read_text(encoding="utf-8"))
    g = _summarize(tp, fp, fn)
    ind = _summarize(itp, ifp, ifn)
    prithvi_row = {
        "name": "Prithvi-EO-2.0-300M-TL-Sen1Floods11",
        **g,
        "india_iou": ind["iou"],
        "india_f1": ind["f1"],
        "chips_evaluated": n,
        "india_chips_evaluated": inn,
        "runtime_s": round(time.perf_counter() - t0, 2),
        "ground_truth": "Sen1Floods11 hand labels",
    }
    bench["models"] = [prithvi_row] + [m for m in bench["models"] if "prithvi" not in m["name"].lower()]
    bench_path.write_text(json.dumps(bench, indent=2), encoding="utf-8")
    print(json.dumps(prithvi_row, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
