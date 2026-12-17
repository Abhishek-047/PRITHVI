"""Contract tests for prithvi_api FastAPI endpoints."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
for pkg in ("core", "ingest", "hazards", "twin", "safepath", "api"):
    src = ROOT / "packages" / pkg / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

from prithvi_api.app import app, state  # noqa: E402
from prithvi_ingest.region_builder import RegionBuilder  # noqa: E402


class TestApiEndpoints(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        state.region_builder = RegionBuilder(data_root=self.tmp.name)
        state.regions.clear()
        state.jobs.clear()
        state.scenarios.clear()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_health_and_sources(self) -> None:
        resp = self.client.get("/v1/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

        resp = self.client.get("/v1/sources/status")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("provenance", resp.json())

    def test_regions_jobs_and_hazards_no_data(self) -> None:
        resp = self.client.post(
            "/v1/regions",
            json={"id": "alps", "name": "Alps", "bbox": [7.0, 46.0, 9.0, 47.0]},
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["region"]["crs"], "EPSG:32632")
        self.assertIn("provenance", data)

        job_resp = self.client.get(f"/v1/jobs/{data['job_id']}")
        self.assertEqual(job_resp.status_code, 200)
        self.assertEqual(job_resp.json()["status"], "no_data")

        haz_resp = self.client.get("/v1/regions/alps/hazards")
        self.assertEqual(haz_resp.status_code, 200)
        self.assertEqual(haz_resp.json()["status"], "no_data")

    def test_scenarios_and_validation_no_data(self) -> None:
        resp = self.client.post("/v1/scenarios", json={"id": "s0"})
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], "no_data")

        resp = self.client.post(
            "/v1/scenarios",
            json={"id": "s1", "region_id": "alps", "base_severities": {"flood": 0.4}, "rainfall_multiplier": 1.5},
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(resp.json()["scenario"]["steps"]), 4)

        val = self.client.get("/v1/scenarios/s1/validation")
        self.assertEqual(val.status_code, 200)
        self.assertEqual(val.json()["status"], "no_data")

    def test_safepath_and_alerts_no_data(self) -> None:
        route = self.client.post("/v1/safepath/route", json={"region_id": "alps", "origin": "A", "destination": "B"})
        self.assertEqual(route.status_code, 200)
        self.assertEqual(route.json()["status"], "no_data")

        journey = self.client.post("/v1/safepath/journey", json={"region_id": "alps", "mode": "road"})
        self.assertEqual(journey.status_code, 200)
        self.assertEqual(journey.json()["status"], "no_data")

        alerts = self.client.get("/v1/alerts")
        self.assertEqual(alerts.status_code, 200)
        self.assertEqual(alerts.json()["status"], "no_data")


if __name__ == "__main__":
    unittest.main()
