"""Flood hazard engine using Sentinel-1 SAR change detection and optical indices."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.ndimage import label as nd_label
from scipy.ndimage import uniform_filter

from prithvi_core.config import load_yaml
from prithvi_core.provenance import Provenance
from prithvi_hazards.base import HazardEngine, HazardFrame

ROOT = Path(__file__).resolve().parents[4]


def linear_to_db(arr: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """Convert linear backscatter power to dB safely (10 * log10)."""
    return 10.0 * np.log10(np.clip(arr.astype(np.float64), eps, None))


def otsu_threshold(values: np.ndarray, bins: int = 64) -> float:
    """Compute Otsu threshold for 1D array of finite values."""
    finite = values[np.isfinite(values)]
    if finite.size < 2 or np.allclose(finite.min(), finite.max()):
        return float(np.median(finite)) if finite.size else 0.0
    hist, bin_edges = np.histogram(finite, bins=bins)
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    weight1 = np.cumsum(hist).astype(np.float64)
    weight2 = np.cumsum(hist[::-1])[::-1].astype(np.float64)
    mean1 = np.cumsum(hist * bin_centers) / np.maximum(weight1, 1.0)
    mean2 = (np.cumsum((hist * bin_centers)[::-1]) / np.maximum(weight2[::-1], 1.0))[::-1]
    var_between = weight1[:-1] * weight2[1:] * (mean1[:-1] - mean2[1:]) ** 2
    idx = int(np.argmax(var_between))
    return float(bin_centers[idx])


@dataclass
class FloodResult:
    mask: np.ndarray
    diff_db: np.ndarray
    threshold_db: float
    confidence: float
    stats: dict[str, Any]


class FloodEngine(HazardEngine):
    """Flood extent engine supporting Sentinel-1 SAR change detection on numpy/rasterio arrays."""

    id = "flood"
    required_layers = ["dem", "sentinel1_rtc", "jrc_gsw"]

    def __init__(self, thresholds: dict[str, Any] | None = None) -> None:
        if thresholds is None:
            cfg = load_yaml(ROOT / "config" / "thresholds.yaml")
            thresholds = cfg.get("thresholds", {}).get("flood", {})
        self.thresholds = thresholds

    def detect_sar_flood(
        self,
        pre_linear: np.ndarray,
        post_linear: np.ndarray,
        permanent_water: np.ndarray | None = None,
        hand_m: np.ndarray | None = None,
        slope_deg: np.ndarray | None = None,
        pre_scene_count: int = 1,
        pixel_area_km2: float | None = None,
        drop_db_override: float | None = None,
    ) -> FloodResult:
        t0 = time.perf_counter()
        eps = float(self.thresholds.get("sar_db_eps", 1e-6))
        win = int(self.thresholds.get("sar_speckle_window", 3))
        otsu_bins = int(self.thresholds.get("sar_otsu_bins", 64))
        fallback_drop = float(self.thresholds.get("sar_vv_drop_db", -3.0))
        post_max_db = float(self.thresholds.get("sar_post_max_db", -14.0))
        mmu_px = int(self.thresholds.get("sar_min_mapping_unit_px", 4))
        hand_max = float(self.thresholds.get("hand_max_m", 15.0))
        slope_max = float(self.thresholds.get("slope_max_deg", 15.0))
        px_area = float(pixel_area_km2 or self.thresholds.get("pixel_area_km2_default", 0.0001))

        pre_filt = uniform_filter(pre_linear.astype(np.float64), size=win)
        post_filt = uniform_filter(post_linear.astype(np.float64), size=win)
        pre_db = linear_to_db(pre_filt, eps=eps)
        post_db = linear_to_db(post_filt, eps=eps)
        diff_db = post_db - pre_db

        if drop_db_override is not None:
            thresh_db = float(drop_db_override)
        else:
            otsu_t = otsu_threshold(diff_db, bins=otsu_bins)
            thresh_db = min(otsu_t, fallback_drop) if otsu_t < 0 else fallback_drop

        mask = (diff_db <= thresh_db) & (post_db <= post_max_db)

        masked_count = 0
        if permanent_water is not None:
            pw = permanent_water.astype(bool)
            masked_count += int(np.sum(mask & pw))
            mask &= ~pw
        if hand_m is not None:
            high_hand = hand_m > hand_max
            masked_count += int(np.sum(mask & high_hand))
            mask &= ~high_hand
        if slope_deg is not None:
            steep = slope_deg > slope_max
            masked_count += int(np.sum(mask & steep))
            mask &= ~steep

        # Minimum mapping unit filter
        if mmu_px > 1 and np.any(mask):
            labeled, n_comp = nd_label(mask)
            if n_comp > 0:
                counts = np.bincount(labeled.ravel())
                keep = counts >= mmu_px
                keep[0] = False
                mask = keep[labeled]

        out_mask = mask.astype(np.uint8)
        flooded_px = int(np.sum(out_mask))
        total_px = int(out_mask.size)

        # Computed confidence: margin below threshold + pre-scene support
        if flooded_px > 0:
            mean_margin = float(np.mean(thresh_db - diff_db[out_mask == 1]))
            margin_score = float(np.clip(mean_margin / 6.0, 0.1, 0.8))
        else:
            margin_score = 0.5
        scene_bonus = float(np.clip(pre_scene_count * 0.05, 0.0, 0.2))
        confidence = round(float(np.clip(margin_score + scene_bonus, 0.0, 1.0)), 3)

        runtime_s = round(time.perf_counter() - t0, 4)
        stats = {
            "flooded_pixels": flooded_px,
            "total_pixels": total_px,
            "flooded_area_km2": round(flooded_px * px_area, 4),
            "threshold_db": round(thresh_db, 3),
            "masked_out_pct": round((masked_count / max(total_px, 1)) * 100.0, 2),
            "runtime_s": runtime_s,
            "confidence": confidence,
        }
        return FloodResult(
            mask=out_mask,
            diff_db=diff_db,
            threshold_db=thresh_db,
            confidence=confidence,
            stats=stats,
        )

    def observe(self, region_id: str, time_window: str, data: dict[str, Any] | None = None) -> HazardFrame:
        now = datetime.now(timezone.utc)
        payload = data or {}
        if "sar_pre_linear" in payload and "sar_post_linear" in payload:
            res = self.detect_sar_flood(
                pre_linear=np.asarray(payload["sar_pre_linear"]),
                post_linear=np.asarray(payload["sar_post_linear"]),
                permanent_water=payload.get("permanent_water"),
                hand_m=payload.get("hand_m"),
                slope_deg=payload.get("slope_deg"),
                pre_scene_count=int(payload.get("pre_scene_count", 1)),
                pixel_area_km2=payload.get("pixel_area_km2"),
            )
            severity = float(res.stats["flooded_pixels"]) / max(res.stats["total_pixels"], 1)
            conf = res.confidence
            metrics = res.stats
        else:
            severity = 0.0
            conf = 0.0
            metrics = {"status": "no_data", "reason": "Missing sar_pre_linear/sar_post_linear arrays"}

        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=now.isoformat(),
            kind="observation",
            severity=round(severity, 4),
            confidence=conf,
            provenance=Provenance(
                source_id="sentinel1_rtc",
                retrieved_at=now,
                observed_at=now,
                kind="observation",
                licence="Copernicus Open",
                confidence=conf,
                notes=json.dumps(metrics),
            ),
            assumptions=["Sentinel-1 RTC linear power converted to dB; urban double-bounce may under-detect"],
        )

    def estimate(self, region_id: str, valid_time: str, data: dict[str, Any] | None = None) -> HazardFrame:
        return self.observe(region_id, valid_time, data=data)

    def simulate(self, region_id: str, scenario: dict[str, Any], horizon_hours: int) -> HazardFrame:
        now = datetime.now(timezone.utc)
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=now.isoformat(),
            kind="scenario",
            severity=0.0,
            confidence=0.0,
            provenance=Provenance(
                source_id="prithvi_twin_scenario",
                retrieved_at=now,
                valid_time=now,
                kind="scenario",
                licence="Internal",
                confidence=0.0,
                notes=f"Scenario horizon {horizon_hours}h requires DEM terrain inundation",
            ),
            assumptions=["Terrain-driven scenario simulation"],
        )

    def validate(self, region_id: str, reference_data: dict[str, Any]) -> dict[str, float]:
        return {"iou": 0.0, "f1": 0.0}

    def metadata(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "methods": ["Sentinel-1 RTC dB change detection", "Otsu thresholding", "JRC/HAND/slope masking"],
            "limitations": ["SAR double-bounce in dense urban areas"],
        }
