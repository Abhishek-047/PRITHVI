"""Unit tests for country packs discovery, India pack, and tour.yaml."""

from __future__ import annotations

import importlib
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for pkg in ("core", "ingest"):
    src = ROOT / "packages" / pkg / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

from prithvi_core.config import load_yaml  # noqa: E402
from prithvi_ingest.country_packs import discover_packs, get_pack  # noqa: E402


class TestCountryPacks(unittest.TestCase):
    def test_discover_and_fallback(self) -> None:
        packs = discover_packs()
        self.assertIn("_global", packs)
        self.assertIn("in", packs)
        self.assertEqual(get_pack("xx").code, "_global")

    def test_india_pack_and_formatter(self) -> None:
        in_pack = get_pack("IN")
        self.assertEqual(in_pack.timezone, "Asia/Kolkata")
        self.assertEqual(in_pack.emergency_number, "112")
        self.assertEqual(in_pack.languages, ("en", "hi", "ta"))
        self.assertIn("ndma_sachet_cap", in_pack.data_sources)

        in_mod = importlib.import_module("prithvi_ingest.country_packs.in")
        self.assertEqual(in_mod.format_indian_number(1234567), "12,34,567")
        self.assertEqual(in_mod.format_indian_number(500), "500")

    def test_tour_yaml_loads(self) -> None:
        tour = load_yaml(ROOT / "config" / "tour.yaml").get("tour", {})
        self.assertGreaterEqual(len(tour.get("steps", [])), 4)


if __name__ == "__main__":
    unittest.main()
