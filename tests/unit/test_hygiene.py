from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class TestHygiene(unittest.TestCase):
    def test_no_region_test_clutter_in_data(self) -> None:
        regions_dir = ROOT / "data" / "regions"
        if not regions_dir.exists():
            return
        clutter = [
            p.name
            for p in regions_dir.iterdir()
            if p.is_dir() and (p.name.startswith("region-") or p.name.endswith("_test") or p.name == "alps")
        ]
        self.assertEqual(clutter, [], f"Found test clutter in data/regions/: {clutter}")


if __name__ == "__main__":
    unittest.main()
