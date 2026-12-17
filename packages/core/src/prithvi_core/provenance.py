"""Provenance envelope model for PRITHVI datasets and outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import ProvenanceError

VALID_KINDS = frozenset({"observation", "forecast", "historical", "ml", "scenario", "reanalysis", "static", "derived"})


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


@dataclass(frozen=True)
class Provenance:
    """Metadata envelope tracking origin, timing, and confidence of data."""

    source_id: str
    retrieved_at: datetime
    observed_at: datetime | None = None
    valid_time: datetime | None = None
    kind: str = "observation"
    licence: str = "CC-BY-4.0"
    confidence: float = 1.0
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.source_id or not self.source_id.strip():
            raise ProvenanceError("source_id must be a non-empty string")
        if self.kind not in VALID_KINDS:
            raise ProvenanceError(
                f"Invalid provenance kind: {self.kind!r}",
                details={"valid_kinds": sorted(VALID_KINDS)},
            )
        if not (0.0 <= self.confidence <= 1.0):
            raise ProvenanceError(
                f"confidence must be between 0.0 and 1.0, got {self.confidence}"
            )
        object.__setattr__(self, "retrieved_at", _ensure_utc(self.retrieved_at))
        if self.observed_at is not None:
            object.__setattr__(self, "observed_at", _ensure_utc(self.observed_at))
        if self.valid_time is not None:
            object.__setattr__(self, "valid_time", _ensure_utc(self.valid_time))

    @property
    def data_age_seconds(self) -> float:
        """Age of the data in seconds relative to retrieved_at (or now if newer)."""
        ref = self.observed_at or self.valid_time or self.retrieved_at
        now = datetime.now(tz=UTC)
        baseline = max(now, self.retrieved_at)
        return max(0.0, (baseline - ref).total_seconds())

    def age_seconds_at(self, at_time: datetime) -> float:
        """Compute data age in seconds at a specific UTC timestamp."""
        ref = self.observed_at or self.valid_time or self.retrieved_at
        target = _ensure_utc(at_time)
        return max(0.0, (target - ref).total_seconds())

    def to_dict(self) -> dict[str, Any]:
        """Serialize provenance to a JSON-compatible dictionary."""
        data = asdict(self)
        data["retrieved_at"] = self.retrieved_at.isoformat()
        data["observed_at"] = self.observed_at.isoformat() if self.observed_at else None
        data["valid_time"] = self.valid_time.isoformat() if self.valid_time else None
        data["data_age_seconds"] = self.data_age_seconds
        return data
