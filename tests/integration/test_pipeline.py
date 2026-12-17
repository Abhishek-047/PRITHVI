"""End-to-end integration test: RegionBuilder -> FloodEngine -> ScenarioEngine -> SafePath -> FastAPI."""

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
from prithvi_hazards.flood import FloodEngine  # noqa: E402
from prithvi_ingest.region_builder import Region, RegionBuilder  # noqa: E402
from prithvi_safepath.graph import GraphEdge, GraphNode, RoadRailGraph  # noqa: E402
from prithvi_twin.twin import ScenarioEngine, compute_impact_from_rasters  # noqa: E402


class TestEndToEndPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        state.region_builder = RegionBuilder(data_root=self.tmp.name)
        state.regions.clear()
        state.jobs.clear()
        state.scenarios.clear()
        state.graphs.clear()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_full_pipeline_region_to_safepath_api(self) -> None:
        # 1. RegionBuilder via POST /v1/regions
        reg_resp = self.client.post(
            "/v1/regions",
            json={
                "id": "assam_test",
                "name": "Assam Flood Zone",
                "bbox": [92.5, 26.0, 93.2, 26.6],
                "dem_available": True,
                "osm_elements": [{"type": "node", "id": 1}, {"type": "way", "id": 10}],
            },
        )
        self.assertEqual(reg_resp.status_code, 201)
        self.assertEqual(reg_resp.json()["region"]["crs"], "EPSG:32646")

        # 2. FloodEngine on 2D SAR rasters
        flood = FloodEngine()
        frame = flood.observe(
            "assam_test",
            {
                "sar_pre_vv": [[-10.0, -10.0], [-10.0, -10.0]],
                "sar_post_vv": [[-16.0, -16.0], [-10.0, -10.0]],
            },
        )
        self.assertGreaterEqual(frame.severity, 0.0)
        self.assertLessEqual(frame.severity, 1.0)

        # 3. Impact & ScenarioEngine via POST /v1/scenarios
        impact = compute_impact_from_rasters(
            [[1, 1], [0, 0]],
            pixel_area_km2=0.0009,
            worldpop_raster=[[50.0, 60.0], [10.0, 10.0]],
        )
        self.assertEqual(impact.people_exposed, 110)

        scen_resp = self.client.post(
            "/v1/scenarios",
            json={
                "id": "scen_assam",
                "region_id": "assam_test",
                "base_severities": {"flood": frame.severity},
                "rainfall_multiplier": 1.2,
            },
        )
        self.assertEqual(scen_resp.status_code, 201)
        self.assertEqual(len(scen_resp.json()["scenario"]["steps"]), 4)

        # 4. SafePath graph + POST /v1/safepath/route
        g = RoadRailGraph()
        g.add_node(GraphNode(id="A", lon=92.6, lat=26.1, elevation_m=60.0))
        g.add_node(GraphNode(id="B", lon=92.7, lat=26.2, elevation_m=65.0))
        g.add_edge(GraphEdge(id="e1", source="A", target="B", length_km=5.0, travel_time_min=10.0, mode="road"))
        state.graphs["assam_test"] = g

        route_resp = self.client.post(
            "/v1/safepath/route",
            json={
                "region_id": "assam_test",
                "origin": {"lon": 92.6, "lat": 26.1},
                "destination": {"lon": 92.7, "lat": 26.2},
            },
        )
        self.assertEqual(route_resp.status_code, 200)
        self.assertEqual(route_resp.json()["framing"], "lower estimated risk")
        self.assertGreaterEqual(len(route_resp.json()["paths"]), 1)


if __name__ == "__main__":
    unittest.main()
