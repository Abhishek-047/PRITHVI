"""Base abstractions for PRITHVI hazard engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class HazardFrame:
    """Standardized output frame produced by every HazardEngine."""

    region_id: str
    hazard_id: str
    valid_time: str
    kind: str  # "observation" | "estimate" | "simulation"
    severity: float  # normalized [0.0, 1.0]
    confidence: float  # normalized [0.0, 1.0]
    provenance: dict[str, Any]
    assumptions: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


class HazardEngine(ABC):
    """Abstract base class for all hazard engines."""

    id: str
    required_layers: tuple[str, ...]

    @abstractmethod
    def observe(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        """Produce an observation-backed HazardFrame from ingested layers."""

    @abstractmethod
    def estimate(self, region_id: str, layers: dict[str, Any], valid_time: str) -> HazardFrame:
        """Produce a model/heuristic estimate HazardFrame."""

    @abstractmethod
    def simulate(
        self,
        region_id: str,
        layers: dict[str, Any],
        valid_time: str,
        scenario: dict[str, Any] | None = None,
    ) -> HazardFrame:
        """Produce a scenario simulation HazardFrame."""

    def validate(self, layers: dict[str, Any]) -> list[str]:
        """Return list of missing required layer names."""
        return [layer for layer in self.required_layers if layer not in layers]

    def metadata(self) -> dict[str, Any]:
        """Return engine metadata."""
        return {
            "id": self.id,
            "required_layers": list(self.required_layers),
            "class": self.__class__.__name__,
        }
