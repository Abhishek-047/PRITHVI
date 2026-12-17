"""Unit tests for RegionBuilder across 3 geographically diverse regions."""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for pkg in ("core", "ingest"):
    src = ROOT / "packages" / pkg / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

from prithvi_core.errors import GeoError  # noqa: E402
from prithvi_ingest.region_builder import Region, RegionBuilder  # noqa: E402


class TestRegionBuilder(unittest.TestCase):
    def test_three_diverse_regions_zero_code_changes(self) -> None:
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            builder = RegionBuilder(data_root=Path(tmp))
        sample_osm = [
            {"type": "node", "id": 1},
            {"type": "node", "id": 2},
            {"type": "way", "id": 10},
        ]

        regions = [
            # South Asia (Western Himalaya)
            (Region(id="south_asia_test", name="Western Himalaya", bbox=(76.5, 30.5, 78.0, 32.0)), 32643),
            # Europe (Alps)
            (Region(id="europe_test", name="Swiss Alps", bbox=(7.0, 46.0, 9.0, 47.0)), 32632),
            # North America (Pacific Northwest)
            (Region(id="na_test", name="Cascades", bbox=(-122.5, 46.5, -121.0, 48.0)), 32610),
        ]

        for region, expected_epsg in regions:
            manifest = builder.build(region, osm_elements=sample_osm, dem_available=True)
            self.assertEqual(manifest.utm_zone.epsg, expected_epsg)
            self.assertEqual(manifest.region.crs, f"EPSG:{expected_epsg}")
            self.assertGreater(manifest.area_km2, 0.0)
            self.assertEqual(manifest.graph_stats, {"nodes": 2, "edges": 1})
            self.assertTrue(manifest.quality_report.is_valid)
            self.assertEqual(manifest.quality_report.coverage_pct, 100.0)

    def test_area_limit_enforced(self) -> None:
        with self.assertRaises(GeoError):
            Region(
                id="too_large",
                name="Too Large",
                bbox=(0.0, 0.0, 50.0, 50.0),
                max_area_km2=1000.0,
            )


if __name__ == "__main__":
    unittest.main()
