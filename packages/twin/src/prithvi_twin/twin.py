"""Digital Twin state, scenario engine, and real-raster impact summary for PRITHVI."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from prithvi_core.errors import ValidationError
from prithvi_core.provenance import Provenance

DEFAULT_HORIZONS: tuple[float, ...] = (0.0, 3.0, 6.0, 12.0)


@dataclass(frozen=True)
class ImpactSummary:
    """Exposure and infrastructure impact metrics computed from real rasters/graphs."""

    affected_area_km2: float
    people_exposed: int | None
    buildings_exposed: int | None
    facilities_cut_off: int | None
    road_km_impassable: float | None
    rail_km_exposed: float | None


@dataclass(frozen=True)
class DigitalTwinState:
    """Snapshot of regional hazard state and exposure at a given horizon."""

    region_id: str
    valid_time: datetime
    horizon_hours: float
    hazard_severities: dict[str, float]
    impact: ImpactSummary | None
    provenance: Provenance


def compute_impact_from_rasters(
    flood_mask: Sequence[Sequence[int]],
    *,
    pixel_area_km2: float,
    worldpop_raster: Sequence[Sequence[float]] | None = None,
    buildings_exposed: int | None = None,
    facilities_cut_off: int | None = None,
    road_km_impassable: float | None = None,
    rail_km_exposed: float | None = None,
) -> ImpactSummary:
    """Compute ImpactSummary from a real binary flood mask and optional exposure layers."""
    flooded_pixels = sum(1 for row in flood_mask for cell in row if cell)
    affected_area = round(flooded_pixels * pixel_area_km2, 4)

    people_exposed: int | None = None
    if worldpop_raster is not None:
        total_pop = 0.0
        for f_row, p_row in zip(flood_mask, worldpop_raster, strict=True):
            for f_cell, p_cell in zip(f_row, p_row, strict=True):
                if f_cell:
                    total_pop += float(p_cell)
        people_exposed = int(round(total_pop))

    return ImpactSummary(
        affected_area_km2=affected_area,
        people_exposed=people_exposed,
        buildings_exposed=buildings_exposed,
        facilities_cut_off=facilities_cut_off,
        road_km_impassable=road_km_impassable,
        rail_km_exposed=rail_km_exposed,
    )


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class ScenarioEngine:
    """Generates multi-horizon Digital Twin states and compares scenarios."""

    def simulate_steps(
        self,
        region_id: str,
        base_severities: dict[str, float],
        *,
        rainfall_multiplier: float = 1.0,
        wind_multiplier: float = 1.0,
        horizons: tuple[float, ...] = DEFAULT_HORIZONS,
        impact: ImpactSummary | None = None,
        start_time: datetime | None = None,
    ) -> list[DigitalTwinState]:
        if rainfall_multiplier < 0.0 or wind_multiplier < 0.0:
            raise ValidationError("Scenario multipliers must be non-negative")
        t0 = start_time or datetime.now(tz=UTC)
        states: list[DigitalTwinState] = []

        for h in horizons:
            scaled: dict[str, float] = {}
            for hazard, sev in base_severities.items():
                mult = wind_multiplier if hazard == "wildfire" else rainfall_multiplier
                horizon_factor = 1.0 + 0.08 * (h / 3.0)
                scaled[hazard] = min(1.0, max(0.0, round(sev * mult * horizon_factor, 4)))

            prov = Provenance(
                source_id="scenario_engine",
                retrieved_at=t0,
                valid_time=t0 + timedelta(hours=h),
                kind="derived",
                confidence=max(0.3, round(1.0 - 0.03 * h, 2)),
                notes=f"rain_x={rainfall_multiplier}, wind_x={wind_multiplier}",
            )
            states.append(
                DigitalTwinState(
                    region_id=region_id,
                    valid_time=t0 + timedelta(hours=h),
                    horizon_hours=h,
                    hazard_severities=scaled,
                    impact=impact,
                    provenance=prov,
                )
            )
        return states

    def interpolate(
        self, states: list[DigitalTwinState], target_horizon_hours: float
    ) -> DigitalTwinState:
        """Linearly interpolate DigitalTwinState at any horizon between steps."""
        if not states:
            raise ValidationError("Cannot interpolate empty state list")
        ordered = sorted(states, key=lambda s: s.horizon_hours)
        if target_horizon_hours <= ordered[0].horizon_hours:
            return ordered[0]
        if target_horizon_hours >= ordered[-1].horizon_hours:
            return ordered[-1]

        for i in range(len(ordered) - 1):
            s0, s1 = ordered[i], ordered[i + 1]
            if s0.horizon_hours <= target_horizon_hours <= s1.horizon_hours:
                span = s1.horizon_hours - s0.horizon_hours
                t = (target_horizon_hours - s0.horizon_hours) / span if span > 0 else 0.0
                hazards = {
                    k: round(_lerp(s0.hazard_severities.get(k, 0.0), s1.hazard_severities.get(k, 0.0), t), 4)
                    for k in set(s0.hazard_severities) | set(s1.hazard_severities)
                }
                dt_seconds = (s1.valid_time - s0.valid_time).total_seconds() * t
                return DigitalTwinState(
                    region_id=s0.region_id,
                    valid_time=s0.valid_time + timedelta(seconds=dt_seconds),
                    horizon_hours=target_horizon_hours,
                    hazard_severities=hazards,
                    impact=s0.impact,
                    provenance=s0.provenance,
                )
        return ordered[-1]
