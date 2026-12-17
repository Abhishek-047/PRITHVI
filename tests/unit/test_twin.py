"""Unit tests for prithvi_twin (ScenarioEngine, real-raster impact, HindcastValidator)."""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for pkg in ("core", "twin"):
    src = ROOT / "packages" / pkg / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

from prithvi_core.errors import ValidationError  # noqa: E402
from prithvi_twin.twin import ScenarioEngine, compute_impact_from_rasters  # noqa: E402
from prithvi_twin.validation import HindcastValidator  # noqa: E402


class TestScenarioEngine(unittest.TestCase):
    def test_compute_impact_from_real_rasters(self) -> None:
        flood_mask = [[1, 0], [1, 1]]
        worldpop = [[100.0, 50.0], [200.0, 25.0]]
        imp = compute_impact_from_rasters(
            flood_mask,
            pixel_area_km2=0.0009,
            worldpop_raster=worldpop,
            road_km_impassable=1.5,
        )
        self.assertAlmostEqual(imp.affected_area_km2, 0.0027)
        self.assertEqual(imp.people_exposed, 325)
        self.assertEqual(imp.road_km_impassable, 1.5)
        self.assertIsNone(imp.buildings_exposed)

    def test_simulate_and_interpolate(self) -> None:
        engine = ScenarioEngine()
        states = engine.simulate_steps("chennai", {"flood": 0.4}, rainfall_multiplier=1.5)
        self.assertEqual([s.horizon_hours for s in states], [0.0, 3.0, 6.0, 12.0])
        self.assertAlmostEqual(states[0].hazard_severities["flood"], 0.6)
        mid = engine.interpolate(states, 1.5)
        self.assertEqual(mid.horizon_hours, 1.5)


class TestHindcastValidator(unittest.TestCase):
    def test_metrics_2d_masks(self) -> None:
        validator = HindcastValidator()
        pred = [[1, 1, 0], [0, 1, 0]]
        ref = [[1, 0, 0], [0, 1, 1]]
        m = validator.evaluate(pred, ref)
        self.assertEqual((m.tp, m.fp, m.fn, m.tn), (2, 1, 1, 2))
        self.assertAlmostEqual(m.iou, 0.5)
        self.assertAlmostEqual(m.f1, 0.6667)

    def test_length_mismatch_raises(self) -> None:
        with self.assertRaises(ValidationError):
            HindcastValidator().evaluate([1, 0], [1])


if __name__ == "__main__":
    unittest.main()
