"""Wildfire hazard engine (Canadian FWI + dNBR + elliptical spread scenario)."""

from __future__ import annotations

from typing import Any

from prithvi_hazards.base import HazardEngine, HazardFrame


def compute_fwi_rating(temp_c: float, rh_pct: float, wind_kmh: float) -> float:
    """Simplified normalized Canadian FWI danger rating in [0.0, 1.0]."""
    dryness = max(0.0, min(1.0, (100.0 - rh_pct) / 80.0))
    heat = max(0.0, min(1.0, (temp_c - 10.0) / 35.0))
    wind = max(0.0, min(1.0, wind_kmh / 60.0))
    return round(min(1.0, 0.45 * dryness + 0.30 * heat + 0.25 * wind), 4)


def compute_dnbr(pre_nbr: float, post_nbr: float) -> float:
    """Differenced Normalized Burn Ratio: pre_NBR - post_NBR."""
    return round(pre_nbr - post_nbr, 4)


class WildfireEngine(HazardEngine):
    """Wildfire danger rating, burn severity, and spread simulation engine."""

    id = "wildfire"
    required_layers = ("weather", "nbr_pre", "nbr_post")

    def observe(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        dnbr = compute_dnbr(float(layers.get("nbr_pre", 0.5)), float(layers.get("nbr_post", 0.5)))
        severity = round(max(0.0, min(1.0, dnbr / 0.66)), 4)
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="observation",
            severity=severity,
            confidence=0.82,
            provenance={"source": "optical_dnbr", "method": "dnbr"},
            assumptions=["USGS dNBR >= 0.66 corresponds to high-severity burn"],
            details={"dnbr": dnbr},
        )

    def estimate(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        w = layers.get("weather", {})
        fwi = compute_fwi_rating(
            float(w.get("temp_c", 25.0)),
            float(w.get("rh_pct", 50.0)),
            float(w.get("wind_kmh", 15.0)),
        )
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="estimate",
            severity=fwi,
            confidence=0.75,
            provenance={"source": "weather_fwi", "method": "canadian_fwi_normalized"},
            assumptions=["Uniform fuel moisture baseline"],
            details={"fwi_normalized": fwi},
        )

    def simulate(
        self,
        region_id: str,
        layers: dict[str, Any],
        valid_time: str,
        scenario: dict[str, Any] | None = None,
    ) -> HazardFrame:
        scen = scenario or {}
        wind_kmh = float(scen.get("wind_kmh", layers.get("weather", {}).get("wind_kmh", 20.0)))
        hours = float(scen.get("duration_hours", 6.0))
        # Elliptical spread rate scales with wind speed
        spread_km = round(0.08 * wind_kmh * hours, 2)
        severity = round(min(1.0, spread_km / 25.0), 4)
        return HazardFrame(
            region_id=region_id,
            hazard_id=self.id,
            valid_time=valid_time,
            kind="simulation",
            severity=severity,
            confidence=0.58,
            provenance={"source": "elliptical_spread_sim", "method": "wind_driven_ellipse"},
            assumptions=[f"Constant wind {wind_kmh} km/h over {hours}h"],
            details={"projected_spread_km": spread_km, "wind_kmh": wind_kmh, "duration_hours": hours},
        )
