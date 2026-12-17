"""Fog Mode: pre-journey disruption & departure verdict for road and rail."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from prithvi_safepath.graph import RoadRailGraph
from prithvi_safepath.risk import EdgeRiskModel
from prithvi_safepath.routing import find_lower_risk_path, latest_departure_window


@dataclass(frozen=True)
class JourneyDisruptionReport:
    """Disruption report for a planned road or rail journey."""

    origin: str
    destination: str
    mode: str  # "road" | "rail"
    verdict: str  # "go_now" | "leave_earlier" | "alternative" | "delay"
    first_disruption_segment: str | None
    first_disruption_time_min: float | None
    latest_departure_min: float | None
    rail_schedule_caveat: str | None = None
    notes: list[str] = field(default_factory=list)


def assess_journey_disruption(
    graph: RoadRailGraph,
    origin: str,
    destination: str,
    mode: str,
    risk_model: EdgeRiskModel,
    hazard_at_time: Callable[[float], dict[str, Any]],
) -> JourneyDisruptionReport:
    """Evaluate a road/rail journey and emit a Fog Mode verdict."""
    now_route = find_lower_risk_path(
        graph, origin, destination, risk_model, hazard_at_time=hazard_at_time, departure_offset_min=0.0, mode=mode
    )
    latest = latest_departure_window(
        graph, origin, destination, risk_model, hazard_at_time=hazard_at_time, mode=mode
    )

    caveat = (
        "Rail exposure reflects physical corridor hazard only; verify live operator schedule/cancellations."
        if mode == "rail"
        else None
    )

    if not now_route.reachable:
        alt_mode = "rail" if mode == "road" else "road"
        alt_route = find_lower_risk_path(
            graph, origin, destination, risk_model, hazard_at_time=hazard_at_time, departure_offset_min=0.0, mode=alt_mode
        )
        verdict = "alternative" if alt_route.reachable else "delay"
        return JourneyDisruptionReport(
            origin=origin,
            destination=destination,
            mode=mode,
            verdict=verdict,
            first_disruption_segment=None,
            first_disruption_time_min=0.0,
            latest_departure_min=latest,
            rail_schedule_caveat=caveat,
            notes=[f"{mode} corridor currently impassable; alternative={alt_route.reachable}"],
        )

    first_seg = now_route.dangerous_segments[0].edge_id if now_route.dangerous_segments else None
    if now_route.dangerous_segments or (latest is not None and latest < 60.0):
        verdict = "leave_earlier"
    else:
        verdict = "go_now"

    return JourneyDisruptionReport(
        origin=origin,
        destination=destination,
        mode=mode,
        verdict=verdict,
        first_disruption_segment=first_seg,
        first_disruption_time_min=0.0 if first_seg else None,
        latest_departure_min=latest,
        rail_schedule_caveat=caveat,
        notes=[now_route.summary],
    )
