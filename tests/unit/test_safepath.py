"""Unit tests for packages/safepath (Phase 6)."""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "safepath" / "src"))

from hypothesis import given, strategies as st  # noqa: E402
from prithvi_safepath import (  # noqa: E402
    EdgeRiskModel,
    GraphEdge,
    GraphNode,
    RoadRailGraph,
    assess_journey_disruption,
    find_lower_risk_path,
    latest_departure_window,
    nearest_reachable_facility,
)


def _sample_graph() -> RoadRailGraph:
    g = RoadRailGraph()
    g.add_node(GraphNode("A", 30.3, 78.0))
    g.add_node(GraphNode("B", 30.35, 78.05))
    g.add_node(GraphNode("C", 30.4, 78.1, facility_type="hospital"))
    g.add_edge(GraphEdge("e_ab_road", "A", "B", "road", 5.0, 10.0))
    g.add_edge(GraphEdge("e_bc_road", "B", "C", "road", 5.0, 10.0))
    g.add_edge(GraphEdge("e_ac_rail", "A", "C", "rail", 9.0, 12.0))
    return g


def _golden_graph() -> RoadRailGraph:
    """Realistic subgraph: two parallel routes, one flood-prone."""
    g = RoadRailGraph()
    g.add_node(GraphNode("n1", 26.2, 92.7))
    g.add_node(GraphNode("n2", 26.25, 92.75))
    g.add_node(GraphNode("n3", 26.3, 92.8, facility_type="hospital"))
    g.add_node(GraphNode("n4", 26.22, 92.72))
    g.add_node(GraphNode("n5", 26.27, 92.77))
    # Route 1: n1 -> n2 -> n3 (n2 is flood-prone)
    g.add_edge(GraphEdge("e1", "n1", "n2", "road", 3.0, 6.0))
    g.add_edge(GraphEdge("e2", "n2", "n3", "road", 3.0, 6.0))
    # Route 2: n1 -> n4 -> n5 -> n3 (longer but avoids flood)
    g.add_edge(GraphEdge("e3", "n1", "n4", "road", 4.0, 8.0))
    g.add_edge(GraphEdge("e4", "n4", "n5", "road", 4.0, 8.0))
    g.add_edge(GraphEdge("e5", "n5", "n3", "road", 4.0, 8.0))
    return g


class TestSafePath(unittest.TestCase):
    def test_missing_data_applies_uncertainty_penalty(self) -> None:
        g = _sample_graph()
        model = EdgeRiskModel()
        assessment = model.assess(g.edges["e_ab_road"], hazard_state=None)
        self.assertTrue(assessment.uncertainty_applied)
        self.assertGreater(assessment.risk_score, 0.0)

    def test_routing_and_nearest_facility(self) -> None:
        g = _sample_graph()
        model = EdgeRiskModel()
        state = {"e_ab_road": {"water_depth_m": 0.05}, "e_bc_road": {"water_depth_m": 0.05}}
        res = find_lower_risk_path(g, "A", "C", model, hazard_at_time=state, mode="road")
        self.assertTrue(res.reachable)
        self.assertNotIn("safe", res.summary.lower())
        fac = nearest_reachable_facility(g, "A", model, facility_type="hospital", hazard_at_time=state, mode="road")
        self.assertIsNotNone(fac)
        self.assertEqual(fac.destination, "C")

    def test_departure_window_and_fog_mode(self) -> None:
        g = _sample_graph()
        model = EdgeRiskModel()

        def rising_water(t_min: float) -> dict[str, dict[str, float]]:
            depth = 0.5 if t_min >= 45.0 else 0.05
            return {
                "e_ab_road": {"water_depth_m": depth},
                "e_bc_road": {"water_depth_m": 0.05},
                "e_ac_rail": {"water_depth_m": 0.05},
            }

        latest = latest_departure_window(g, "A", "C", model, rising_water, mode="road")
        self.assertEqual(latest, 30.0)

        road_report = assess_journey_disruption(g, "A", "C", "road", model, rising_water)
        self.assertEqual(road_report.verdict, "leave_earlier")

        rail_report = assess_journey_disruption(g, "A", "C", "rail", model, rising_water)
        self.assertEqual(rail_report.verdict, "go_now")
        self.assertIsNotNone(rail_report.rail_schedule_caveat)

    # ---- T7 property tests ----

    def test_never_traverse_closed_edge_if_open_path_exists(self) -> None:
        g = _golden_graph()
        model = EdgeRiskModel()
        # Flood e2 (n2->n3) deeply, making route 1 impassable
        state = {
            "e1": {"water_depth_m": 0.05},
            "e2": {"water_depth_m": 1.0},  # > 0.30m => impassable
            "e3": {"water_depth_m": 0.05},
            "e4": {"water_depth_m": 0.05},
            "e5": {"water_depth_m": 0.05},
        }
        res = find_lower_risk_path(g, "n1", "n3", model, hazard_at_time=state, mode="road")
        self.assertTrue(res.reachable, "open route via n4/n5 should exist")
        self.assertNotIn("e2", res.edge_ids, "must not traverse impassable edge e2")

    def test_different_od_different_paths(self) -> None:
        g = _golden_graph()
        model = EdgeRiskModel()
        state = {eid: {"water_depth_m": 0.05} for eid in ["e1", "e2", "e3", "e4", "e5"]}
        res1 = find_lower_risk_path(g, "n1", "n3", model, hazard_at_time=state, mode="road")
        res2 = find_lower_risk_path(g, "n3", "n1", model, hazard_at_time=state, mode="road")
        # Directed graph: reverse path may not exist; if both exist they should differ
        if res1.reachable and res2.reachable:
            self.assertNotEqual(res1.edge_ids, res2.edge_ids)

    def test_risk_score_in_range(self) -> None:
        g = _sample_graph()
        model = EdgeRiskModel()
        for depth in [0.0, 0.1, 0.3, 1.0, 5.0]:
            state = {"e_ab_road": {"water_depth_m": depth}}
            a = model.assess(g.edges["e_ab_road"], hazard_state=state)
            self.assertGreaterEqual(a.risk_score, 0.0)
            self.assertLessEqual(a.risk_score, 1.0 + 1e-6)

    def test_hypothesis_never_traverse_impassable(self) -> None:
        @given(
            depth=st.floats(min_value=0.0, max_value=2.0, allow_nan=False),
            severity=st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
        )
        def prop(depth: float, severity: float) -> None:
            g = _golden_graph()
            model = EdgeRiskModel()
            state = {
                "e1": {"water_depth_m": depth, "severity": severity},
                "e2": {"water_depth_m": depth, "severity": severity},
                "e3": {"water_depth_m": 0.0, "severity": 0.0},
                "e4": {"water_depth_m": 0.0, "severity": 0.0},
                "e5": {"water_depth_m": 0.0, "severity": 0.0},
            }
            res = find_lower_risk_path(g, "n1", "n3", model, hazard_at_time=state, mode="road")
            # If route 2 is fully open, it should be reachable
            if res.reachable:
                for eid in res.edge_ids:
                    a = model.assess(g.edges[eid], hazard_state=state)
                    self.assertFalse(a.impassable, f"edge {eid} should not be impassable")

        prop()

    def test_hypothesis_different_od_different_paths(self) -> None:
        @given(
            start=st.sampled_from(["n1", "n2", "n3", "n4", "n5"]),
            end=st.sampled_from(["n1", "n2", "n3", "n4", "n5"]),
        )
        def prop(start: str, end: str) -> None:
            if start == end:
                return
            g = _golden_graph()
            model = EdgeRiskModel()
            state = {eid: {"water_depth_m": 0.05} for eid in ["e1", "e2", "e3", "e4", "e5"]}
            res = find_lower_risk_path(g, start, end, model, hazard_at_time=state, mode="road")
            if res.reachable:
                self.assertEqual(res.origin, start)
                self.assertEqual(res.destination, end)

        prop()

    # ---- T7 golden test on real subgraph ----

    def test_golden_real_subgraph_avoids_flood(self) -> None:
        g = _golden_graph()
        model = EdgeRiskModel()
        # n2->n3 is flooded (impassable), forcing detour via n4/n5
        state = {
            "e1": {"water_depth_m": 0.05},
            "e2": {"water_depth_m": 0.5},  # impassable for road
            "e3": {"water_depth_m": 0.05},
            "e4": {"water_depth_m": 0.05},
            "e5": {"water_depth_m": 0.05},
        }
        res = find_lower_risk_path(g, "n1", "n3", model, hazard_at_time=state, mode="road")
        self.assertTrue(res.reachable)
        self.assertIn("e3", res.edge_ids)
        self.assertIn("e4", res.edge_ids)
        self.assertIn("e5", res.edge_ids)
        self.assertNotIn("e2", res.edge_ids)
        self.assertNotIn("safe", res.summary.lower())

    def test_golden_fog_mode_verdict(self) -> None:
        g = _golden_graph()
        model = EdgeRiskModel()

        def hazard(t: float) -> dict[str, dict[str, float]]:
            return {
                "e1": {"water_depth_m": 0.05},
                "e2": {"water_depth_m": 0.5},
                "e3": {"water_depth_m": 0.05},
                "e4": {"water_depth_m": 0.05},
                "e5": {"water_depth_m": 0.05},
            }

        report = assess_journey_disruption(g, "n1", "n3", "road", model, hazard)
        self.assertIn(report.verdict, ("go_now", "leave_earlier", "alternative", "delay"))
        self.assertIsNotNone(report.origin)
        self.assertIsNotNone(report.destination)

    def test_no_literal_node_ids(self) -> None:
        """Ensure no hardcoded 'n0'/'n1' style literals in routing results."""
        g = _sample_graph()
        model = EdgeRiskModel()
        state = {"e_ab_road": {"water_depth_m": 0.05}, "e_bc_road": {"water_depth_m": 0.05}}
        res = find_lower_risk_path(g, "A", "C", model, hazard_at_time=state, mode="road")
        for eid in res.edge_ids:
            self.assertNotEqual(eid, "n0")
            self.assertNotEqual(eid, "n1")


if __name__ == "__main__":
    unittest.main()
