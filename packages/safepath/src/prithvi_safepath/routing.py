"""Time-dependent risk-aware routing, facility reachability, and departure windows."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any, Callable

from prithvi_safepath.graph import GraphEdge, RoadRailGraph
from prithvi_safepath.risk import EdgeRiskAssessment, EdgeRiskModel


@dataclass(frozen=True)
class RouteResult:
    """Explainable route result with lower-estimated-risk framing."""

    origin: str
    destination: str
    reachable: bool
    edge_ids: list[str]
    total_time_min: float
    max_edge_risk: float
    mean_edge_risk: float
    dangerous_segments: list[EdgeRiskAssessment]
    summary: str
    assumptions: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)


def find_lower_risk_path(
    graph: RoadRailGraph,
    origin: str,
    destination: str,
    risk_model: EdgeRiskModel,
    hazard_at_time: Callable[[float], dict[str, Any]] | dict[str, Any] | None = None,
    departure_offset_min: float = 0.0,
    mode: str | None = None,
    risk_weight: float = 60.0,
) -> RouteResult:
    """Dijkstra shortest path minimizing travel_time_min + risk_weight * risk_score."""
    if origin not in graph.nodes or destination not in graph.nodes:
        raise KeyError("Origin or destination not in graph")

    # Priority queue: (cost, elapsed_min, node_id, path_edges, assessments)
    pq: list[tuple[float, float, str, list[GraphEdge], list[EdgeRiskAssessment]]] = [
        (0.0, departure_offset_min, origin, [], [])
    ]
    best_cost: dict[str, float] = {origin: 0.0}

    while pq:
        cost, elapsed_min, node_id, path_edges, assessments = heapq.heappop(pq)
        if node_id == destination:
            max_risk = max((a.risk_score for a in assessments), default=0.0)
            mean_risk = sum(a.risk_score for a in assessments) / len(assessments) if assessments else 0.0
            dangerous = [a for a in assessments if a.risk_score >= 0.5]
            return RouteResult(
                origin=origin,
                destination=destination,
                reachable=True,
                edge_ids=[e.id for e in path_edges],
                total_time_min=round(elapsed_min - departure_offset_min, 2),
                max_edge_risk=round(max_risk, 4),
                mean_edge_risk=round(mean_risk, 4),
                dangerous_segments=dangerous,
                summary="Route with lower estimated risk (conditions subject to change)",
                assumptions=[
                    "Travel times assume nominal speed; risk_weight penalizes high-hazard edges",
                    "Missing hazard data incurs explicit uncertainty penalty",
                ],
                provenance={"router": "time_dependent_dijkstra", "mode": mode or "all"},
            )

        if cost > best_cost.get(node_id, float("inf")):
            continue

        state = hazard_at_time(elapsed_min) if callable(hazard_at_time) else hazard_at_time
        for edge in graph.outgoing(node_id, mode=mode):
            assessment = risk_model.assess(edge, state)
            if assessment.impassable:
                continue
            next_elapsed = elapsed_min + edge.travel_time_min
            next_cost = cost + edge.travel_time_min + risk_weight * assessment.risk_score
            if next_cost < best_cost.get(edge.target, float("inf")):
                best_cost[edge.target] = next_cost
                heapq.heappush(
                    pq,
                    (next_cost, next_elapsed, edge.target, [*path_edges, edge], [*assessments, assessment]),
                )

    return RouteResult(
        origin=origin,
        destination=destination,
        reachable=False,
        edge_ids=[],
        total_time_min=0.0,
        max_edge_risk=1.0,
        mean_edge_risk=1.0,
        dangerous_segments=[],
        summary="No passable route found under current hazard thresholds",
        assumptions=["All candidate paths exceeded critical impassability threshold"],
        provenance={"router": "time_dependent_dijkstra", "mode": mode or "all"},
    )


def nearest_reachable_facility(
    graph: RoadRailGraph,
    origin: str,
    risk_model: EdgeRiskModel,
    facility_type: str | None = None,
    hazard_at_time: Callable[[float], dict[str, Any]] | dict[str, Any] | None = None,
    mode: str | None = None,
) -> RouteResult | None:
    """Return the lowest-cost reachable facility RouteResult, or None if none reachable."""
    candidates = graph.facilities(facility_type=facility_type)
    best: RouteResult | None = None
    for fac in candidates:
        res = find_lower_risk_path(
            graph, origin, fac.id, risk_model, hazard_at_time=hazard_at_time, mode=mode
        )
        if res.reachable and (
            best is None
            or (res.total_time_min + 60.0 * res.max_edge_risk)
            < (best.total_time_min + 60.0 * best.max_edge_risk)
        ):
            best = res
    return best


def latest_departure_window(
    graph: RoadRailGraph,
    origin: str,
    destination: str,
    risk_model: EdgeRiskModel,
    hazard_at_time: Callable[[float], dict[str, Any]],
    candidate_offsets_min: list[float] | None = None,
    mode: str | None = None,
) -> float | None:
    """Return the latest departure offset (minutes) that still yields a reachable route, or None."""
    offsets = sorted(candidate_offsets_min or [0.0, 30.0, 60.0, 120.0, 180.0])
    latest: float | None = None
    for offset in offsets:
        res = find_lower_risk_path(
            graph, origin, destination, risk_model, hazard_at_time=hazard_at_time, departure_offset_min=offset, mode=mode
        )
        if res.reachable:
            latest = offset
    return latest
