"""Edge risk model using config/thresholds.yaml and explicit uncertainty penalties."""

from __future__ import annotations

import pathlib
from dataclasses import dataclass, field
from typing import Any

from prithvi_core.config import load_yaml

from prithvi_safepath.graph import GraphEdge

DEFAULT_MISSING_DATA_PENALTY = 0.25


@dataclass(frozen=True)
class EdgeRiskAssessment:
    """Risk assessment for a single directed edge at a given time."""

    edge_id: str
    risk_score: float  # [0.0, 1.0+]
    impassable: bool
    reasons: list[str] = field(default_factory=list)
    uncertainty_applied: bool = False


class EdgeRiskModel:
    """Computes edge risk from hazard depth/severity and missing-data uncertainty."""

    def __init__(self, thresholds_path: pathlib.Path | str | None = None) -> None:
        root = pathlib.Path(__file__).resolve().parents[4]
        path = pathlib.Path(thresholds_path) if thresholds_path else root / "config" / "thresholds.yaml"
        data = load_yaml(path) if path.exists() else {}
        self._thresholds: dict[str, Any] = data.get("thresholds", {})

    @property
    def critical_threshold(self) -> float:
        levels = self._thresholds.get("risk_levels", {})
        return float(levels.get("critical", 0.90))

    def assess(self, edge: GraphEdge, hazard_state: dict[str, Any] | None = None) -> EdgeRiskAssessment:
        """Assess edge risk. Never claims a route is 'safe'; reports 'lower estimated risk'."""
        reasons: list[str] = []
        uncertainty = False

        if hazard_state is None or edge.id not in hazard_state:
            risk = DEFAULT_MISSING_DATA_PENALTY
            uncertainty = True
            reasons.append("missing_hazard_data: uncertainty penalty applied")
        else:
            entry = hazard_state[edge.id]
            depth_m = float(entry.get("water_depth_m", 0.0))
            severity = float(entry.get("severity", 0.0))
            # Depth-disruption curve: >= 0.30m road / >= 0.50m rail approaches critical
            depth_limit = 0.50 if edge.mode == "rail" else 0.30
            depth_risk = min(1.0, depth_m / depth_limit) if depth_m > 0.0 else 0.0
            risk = max(severity, depth_risk)
            if depth_m > 0.0:
                reasons.append(f"water_depth={depth_m:.2f}m")
            if severity > 0.0:
                reasons.append(f"hazard_severity={severity:.2f}")
            if edge.is_tunnel and depth_m > 0.05:
                risk = min(1.0, risk + 0.25)
                reasons.append("tunnel_flooding_amplification")
            if edge.is_bridge and severity >= 0.5:
                risk = min(1.0, risk + 0.15)
                reasons.append("bridge_scour_or_wind_exposure")

        impassable = risk >= self.critical_threshold
        if not reasons:
            reasons.append("lower estimated risk based on available observations")

        return EdgeRiskAssessment(
            edge_id=edge.id,
            risk_score=round(risk, 4),
            impassable=impassable,
            reasons=reasons,
            uncertainty_applied=uncertainty,
        )
