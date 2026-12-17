"""Contract and unit tests for prithvi_ingest."""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for pkg in ("core", "ingest"):
    src = ROOT / "packages" / pkg / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

from prithvi_core.errors import IngestError  # noqa: E402
from prithvi_ingest.base import BaseAdapter, CircuitState  # noqa: E402
from prithvi_ingest.cap import CapAdapter  # noqa: E402
from prithvi_ingest.open_meteo import OpenMeteoAdapter  # noqa: E402
from prithvi_ingest.osm import OsmAdapter  # noqa: E402
from prithvi_ingest.registry import DataSourceRegistry  # noqa: E402
from prithvi_ingest.stac import StacAdapter  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


class TestRegistry(unittest.TestCase):
    def test_load_registry(self) -> None:
        reg = DataSourceRegistry.from_yaml(ROOT / "config" / "data_sources.yaml")
        self.assertIn("open_meteo", reg.list_sources())
        self.assertIsNotNone(reg.get("open_meteo"))


class TestBaseAdapter(unittest.TestCase):
    def test_retry_then_succeed(self) -> None:
        attempts = {"n": 0}

        def flaky_transport(url: str, timeout: float) -> bytes:
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise TimeoutError("transient")
            return b"ok"

        adapter = BaseAdapter(
            source_id="test_src",
            max_retries=2,
            backoff_base_s=0.0,
            transport=flaky_transport,
        )
        self.assertEqual(adapter.fetch_bytes("http://localhost/test"), b"ok")
        self.assertEqual(adapter.health.consecutive_failures, 0)
        self.assertEqual(adapter.health.circuit_state, CircuitState.CLOSED)

    def test_circuit_breaker_opens(self) -> None:
        def failing_transport(url: str, timeout: float) -> bytes:
            raise ConnectionError("down")

        adapter = BaseAdapter(
            source_id="test_src",
            max_retries=0,
            backoff_base_s=0.0,
            failure_threshold=2,
            recovery_timeout_s=60.0,
            transport=failing_transport,
        )
        with self.assertRaises(IngestError):
            adapter.fetch_bytes("http://localhost/test")
        self.assertEqual(adapter.health.circuit_state, CircuitState.CLOSED)

        with self.assertRaises(IngestError):
            adapter.fetch_bytes("http://localhost/test")
        self.assertEqual(adapter.health.circuit_state, CircuitState.OPEN)

        # Subsequent call fails fast without hitting transport
        with self.assertRaises(IngestError) as ctx:
            adapter.fetch_bytes("http://localhost/test")
        self.assertIn("Circuit breaker OPEN", str(ctx.exception))


class TestAdaptersWithFixtures(unittest.TestCase):
    def test_open_meteo_fixture(self) -> None:
        raw = (FIXTURES / "open_meteo_sample.json").read_bytes()
        adapter = OpenMeteoAdapter(transport=lambda u, t: raw)
        res = adapter.fetch_forecast("http://localhost/forecast", lon=77.1734, lat=31.1048)
        self.assertEqual(res.provenance.source_id, "open_meteo")
        self.assertEqual(res.provenance.kind, "forecast")
        self.assertIn("hourly", res.data)

    def test_stac_fixture(self) -> None:
        raw = (FIXTURES / "stac_sample.json").read_bytes()
        adapter = StacAdapter(transport=lambda u, t: raw)
        res = adapter.fetch_items("http://localhost/stac")
        self.assertEqual(res.provenance.source_id, "stac_copernicus")
        self.assertEqual(len(res.data["features"]), 1)

    def test_osm_fixture(self) -> None:
        raw = (FIXTURES / "osm_sample.json").read_bytes()
        adapter = OsmAdapter(transport=lambda u, t: raw)
        res = adapter.fetch_overpass("http://localhost/overpass")
        self.assertEqual(res.provenance.source_id, "osm_overpass")
        self.assertEqual(len(res.data["elements"]), 2)

    def test_cap_xml_fixture(self) -> None:
        raw = (FIXTURES / "cap_sample.xml").read_bytes()
        adapter = CapAdapter(transport=lambda u, t: raw)
        res = adapter.fetch_alerts("http://localhost/cap")
        self.assertEqual(res.provenance.source_id, "cap_alerts")
        self.assertEqual(res.data["identifier"], "PRITHVI-CAP-2026-001")
        self.assertEqual(res.data["severity"], "Severe")


if __name__ == "__main__":
    unittest.main()
