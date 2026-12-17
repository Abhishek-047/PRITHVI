import unittest

import numpy as np

from prithvi_hazards.flood import FloodEngine, linear_to_db


class TestFloodEngine(unittest.TestCase):
    def test_linear_to_db_handles_zeros(self) -> None:
        arr = np.array([[0.0, 0.01], [0.1, 1.0]])
        db = linear_to_db(arr, eps=1e-6)
        self.assertTrue(np.all(np.isfinite(db)))
        self.assertAlmostEqual(float(db[1, 1]), 0.0, places=5)

    def test_shape_and_permanent_water_masking(self) -> None:
        pre = np.full((16, 16), 0.1, dtype=np.float32)
        post = np.full((16, 16), 0.1, dtype=np.float32)
        post[2:10, 2:10] = 0.005  # strong backscatter drop
        perm_water = np.zeros((16, 16), dtype=np.uint8)
        perm_water[2:6, 2:6] = 1

        engine = FloodEngine()
        res = engine.detect_sar_flood(pre, post, permanent_water=perm_water)
        self.assertEqual(res.mask.shape, pre.shape)
        self.assertEqual(int(np.sum(res.mask[perm_water == 1])), 0)
        self.assertGreater(res.stats["flooded_pixels"], 0)
        self.assertGreater(res.confidence, 0.0)

    def test_threshold_monotonicity(self) -> None:
        pre = np.full((12, 12), 0.1, dtype=np.float32)
        post = np.full((12, 12), 0.01, dtype=np.float32)
        engine = FloodEngine()
        strict = engine.detect_sar_flood(pre, post, drop_db_override=-12.0)
        loose = engine.detect_sar_flood(pre, post, drop_db_override=-3.0)
        self.assertLessEqual(strict.stats["flooded_pixels"], loose.stats["flooded_pixels"])

    def test_simulate_returns_scenario_kind(self) -> None:
        engine = FloodEngine()
        frame = engine.simulate("assam_2022", {"rain_multiplier": 1.5}, horizon_hours=6)
        self.assertEqual(frame.kind, "scenario")


if __name__ == "__main__":
    unittest.main()
