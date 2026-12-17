"""Unit tests for prithvi_core (config, provenance, logging, errors, geo)."""

from __future__ import annotations

import json
import logging
import pathlib
import sys
import unittest
from datetime import UTC, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[2]
CORE_SRC = ROOT / "packages" / "core" / "src"
if str(CORE_SRC) not in sys.path:
    sys.path.insert(0, str(CORE_SRC))

from prithvi_core.config import load_config  # noqa: E402
from prithvi_core.errors import ConfigError, GeoError, PrithviError, ProvenanceError  # noqa: E402
from prithvi_core.geo import normalize_lon, select_utm_zone, validate_wgs84  # noqa: E402
from prithvi_core.logging import JsonFormatter, get_logger  # noqa: E402
from prithvi_core.provenance import Provenance  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_load_config_success(self) -> None:
        cfg = load_config(ROOT / "config")
        self.assertEqual(cfg.regions.default_region, "himalaya_west")
        self.assertIn("himalaya_west", cfg.regions.definitions)
        self.assertIn("flood", cfg.hazards.supported)
        self.assertEqual(cfg.deploy.api_port, 8000)

    def test_load_config_missing_dir(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(ROOT / "nonexistent_config")


class TestProvenance(unittest.TestCase):
    def test_provenance_valid_and_age(self) -> None:
        t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
        t1 = t0 + timedelta(seconds=120)
        prov = Provenance(
            source_id="copernicus_dem",
            retrieved_at=t1,
            observed_at=t0,
            kind="static",
            confidence=0.95,
        )
        self.assertEqual(prov.age_seconds_at(t1), 120.0)
        d = prov.to_dict()
        self.assertEqual(d["source_id"], "copernicus_dem")
        self.assertEqual(d["confidence"], 0.95)

    def test_provenance_invalid_confidence(self) -> None:
        with self.assertRaises(ProvenanceError):
            Provenance(
                source_id="test",
                retrieved_at=datetime.now(tz=UTC),
                confidence=1.5,
            )


class TestGeo(unittest.TestCase):
    def test_validate_wgs84(self) -> None:
        self.assertEqual(validate_wgs84(78.0, 31.0), (78.0, 31.0))
        with self.assertRaises(GeoError):
            validate_wgs84(181.0, 0.0)
        with self.assertRaises(GeoError):
            validate_wgs84(0.0, -91.0)

    def test_normalize_lon_antimeridian(self) -> None:
        self.assertEqual(normalize_lon(181.0), -179.0)
        self.assertEqual(normalize_lon(-181.0), 179.0)
        self.assertEqual(normalize_lon(180.0), 180.0)

    def test_select_utm_zone(self) -> None:
        himalaya = select_utm_zone(78.0, 31.0)
        self.assertEqual(himalaya.zone, 44)
        self.assertEqual(himalaya.hemisphere, "N")
        self.assertEqual(himalaya.epsg, 32644)
        self.assertFalse(himalaya.is_polar)

        north_pole = select_utm_zone(0.0, 85.0)
        self.assertTrue(north_pole.is_polar)
        self.assertEqual(north_pole.label, "UPS_N")

        south_pole = select_utm_zone(0.0, -82.0)
        self.assertTrue(south_pole.is_polar)
        self.assertEqual(south_pole.label, "UPS_S")


class TestLoggingAndErrors(unittest.TestCase):
    def test_json_formatter(self) -> None:
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="prithvi.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        record.context = {"region": "himalaya_west"}
        parsed = json.loads(formatter.format(record))
        self.assertEqual(parsed["level"], "INFO")
        self.assertEqual(parsed["message"], "hello")
        self.assertEqual(parsed["context"]["region"], "himalaya_west")
        self.assertIsNotNone(get_logger("prithvi.test"))

    def test_error_to_dict(self) -> None:
        err = PrithviError("boom", code="BOOM", details={"k": "v"})
        self.assertEqual(err.to_dict(), {"error": "BOOM", "message": "boom", "details": {"k": "v"}})


if __name__ == "__main__":
    unittest.main()
