"""Extreme weather hazard engine (config/thresholds.yaml + CAP alerts)."""

from __future__ import annotations

import pathlib
from typing import Any

from prithvi_core.config import load_yaml

from prithvi_hazards.base import HazardEngine, HazardFrame


class ExtremeWeatherEngine(HazardEngine):
    """Evaluates threshold exceedances from config/thresholds.yaml alongside CAP alerts."""

    id = "extreme_weather"
    required_layers = ("weather", "cap_alerts")

    def __init__(self, thresholds_path: pathlib.Path | str | None = None) -> None:
        root = pathlib.Path(__file__).resolve().parents[4]
        path = pathlib.Path(thresholds_path) if thresholds_path else root / "config" / "thresholds.yaml"
        data = load_yaml(path) if path.exists() else {}
        self._thresholds: dict[str, Any] = data.get("thresholds", {})

    def observe(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        alerts = layers.get("cap_alerts", [])
        active_count = len(alerts) if isinstance(alerts, list) else 0
        severity = round(min(1.0, active_count * 0.35), 4)
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="observation",
            severity=severity,
            confidence=0.9 if active_count > 0 else 0.7,
            provenance={"source": "cap_feed", "method": "cap_alert_count"},
            assumptions=["Each active CAP alert contributes 0.35 normalized severity"],
            details={"active_cap_alerts": active_count},
        )

    def estimate(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        w = layers.get("weather", {})
        risk_index = float(w.get("composite_risk", 0.0))
        levels = self._thresholds.get("risk_levels", {})
        matched_level = "normal"
        for name in ("critical", "high", "moderate", "low"):
            if name in levels and risk_index >= float(levels[name]):
                matched_level = name
                break

        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="estimate",
            severity=round(max(0.0, min(1.0, risk_index)), 4),
            confidence=0.78,
            provenance={"source": "thresholds_yaml", "method": "risk_level_classification"},
            assumptions=["Thresholds loaded from config/thresholds.yaml"],
            details={"risk_level": matched_level, "composite_risk": risk_index},
        )

    def simulate(
        self,
        region_id: str,
        layers: dict[str, Any],
        valid_time: str,
        scenario: dict[str, Any] | None = None,
    ) -> HazardFrame:
        scen = scenario or {}
        boost = float(scen.get("intensity_boost", 0.2))
        base = self.estimate(region_id, layers, valid_time)
        severity = round(min(1.0, base.severity + boost), 4)
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="simulation",
            severity=severity,
            confidence=0.6,
            provenance={"source": "weather_scenario", "method": "intensity_boost"},
            assumptions=[f"Additive intensity boost of +{boost}"],
            details={"baseline_severity": base.severity, "intensity_boost": boost},
        )
