"""Run FloodEngine on real ASSAM_2022 Sentinel-1 RTC + DEM slope rasters and generate preview.png."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "hazards" / "src"))

from prithvi_core.config import load_yaml
from prithvi_hazards.flood import FloodEngine, linear_to_db


def main() -> int:
    region_dir = ROOT / "data" / "regions" / "assam_2022"
    pre_path = region_dir / "s1_pre_median.tif"
    post_path = region_dir / "s1_post.tif"
    dem_path = region_dir / "dem_glo30.tif"
    out_dir = region_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    thresh_cfg = load_yaml(ROOT / "config" / "thresholds.yaml").get("thresholds", {}).get("flood", {})
    scale = int(thresh_cfg.get("sar_downsample_scale", 2))
    perm_water_db = float(thresh_cfg.get("sar_perm_water_db", -17.0))
    units_path = region_dir / "s1_pre_median_units.json"
    pre_scene_count = 1
    if units_path.exists():
        pre_scene_count = int(json.loads(units_path.read_text(encoding="utf-8")).get("scene_count", 1))
    with rasterio.open(pre_path) as src_pre, rasterio.open(post_path) as src_post:
        h = src_pre.height // scale
        w = src_pre.width // scale
        pre_arr = src_pre.read(1, out_shape=(h, w), resampling=Resampling.average)
        post_arr = src_post.read(1, out_shape=(h, w), resampling=Resampling.average)
        profile = src_pre.profile.copy()
        transform = src_pre.transform * src_pre.transform.scale(
            src_pre.width / w, src_pre.height / h
        )
        px_area_km2 = (abs(transform.a) * abs(transform.e)) / 1e6
        profile.update(
            driver="GTiff",
            height=h,
            width=w,
            transform=transform,
            dtype="uint8",
            count=1,
            nodata=0,
            compress="deflate",
        )
        dst_crs = src_pre.crs

    # Reproject DEM to SAR grid and compute slope (degrees)
    slope_deg: np.ndarray | None = None
    if dem_path.exists():
        dem_reproj = np.zeros((h, w), dtype=np.float32)
        with rasterio.open(dem_path) as dsrc:
            reproject(
                source=rasterio.band(dsrc, 1),
                destination=dem_reproj,
                src_transform=dsrc.transform,
                src_crs=dsrc.crs,
                dst_transform=transform,
                dst_crs=dst_crs,
                resampling=Resampling.bilinear,
            )
        gy, gx = np.gradient(dem_reproj, abs(transform.e), abs(transform.a))
        slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))

    pre_db = linear_to_db(pre_arr)
    perm_water_proxy = (pre_db < perm_water_db).astype(np.uint8)

    engine = FloodEngine()
    res = engine.detect_sar_flood(
        pre_arr,
        post_arr,
        permanent_water=perm_water_proxy,
        slope_deg=slope_deg,
        pre_scene_count=pre_scene_count,
        pixel_area_km2=px_area_km2,
    )

    mask_path = out_dir / "flood_mask.tif"
    with rasterio.open(mask_path, "w", **profile) as dst:
        dst.write(res.mask, 1)

    stats_path = out_dir / "stats.json"
    stats_path.write_text(json.dumps(res.stats, indent=2), encoding="utf-8")

    # Generate 4-panel preview PNG (downsampled for plotting)
    step = max(1, h // 600)
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    axes[0].imshow(pre_db[::step, ::step], cmap="gray", vmin=-25, vmax=0)
    axes[0].set_title("Pre-event (dB)")
    axes[1].imshow(linear_to_db(post_arr)[::step, ::step], cmap="gray", vmin=-25, vmax=0)
    axes[1].set_title("Post-event (dB)")
    axes[2].imshow(res.diff_db[::step, ::step], cmap="RdBu", vmin=-10, vmax=10)
    axes[2].set_title("Diff (Post - Pre dB)")
    axes[3].imshow(res.mask[::step, ::step], cmap="Blues", vmin=0, vmax=1)
    axes[3].set_title(f"Flood Mask ({res.stats['flooded_area_km2']} km2)")
    for ax in axes:
        ax.axis("off")
    plt.tight_layout()
    preview_path = out_dir / "preview.png"
    plt.savefig(preview_path, dpi=150)
    plt.close(fig)

    print(json.dumps(res.stats, indent=2))
    print(f"Preview saved: {preview_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
