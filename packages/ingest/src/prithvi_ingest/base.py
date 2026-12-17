"""Base adapter with retry/backoff, circuit breaker, Provenance, and SourceHealth."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from prithvi_core.errors import IngestError
from prithvi_core.provenance import Provenance


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class SourceHealth:
    """Health metrics for an external data source."""

    source_id: str
    consecutive_failures: int = 0
    total_requests: int = 0
    total_failures: int = 0
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    last_error: str | None = None
    circuit_state: CircuitState = CircuitState.CLOSED


@dataclass(frozen=True)
class IngestResult:
    """Standardized ingestion output with Provenance envelope."""

    data: Any
    provenance: Provenance


TransportFn = Callable[[str, float], bytes]


def default_http_transport(url: str, timeout_s: float) -> bytes:
    """Default stdlib HTTP GET transport."""
    req = urllib.request.Request(url, headers={"User-Agent": "PRITHVI/0.1"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
        return bytes(resp.read())


@dataclass
class BaseAdapter:
    """Generic data source adapter with retry, backoff, and circuit breaker."""

    source_id: str
    licence: str = "CC-BY-4.0"
    max_retries: int = 2
    backoff_base_s: float = 0.05
    timeout_s: float = 10.0
    failure_threshold: int = 3
    recovery_timeout_s: float = 30.0
    transport: TransportFn = default_http_transport
    health: SourceHealth = field(init=False)
    _opened_at: float | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.health = SourceHealth(source_id=self.source_id)

    def _check_circuit(self) -> None:
        if self.health.circuit_state == CircuitState.OPEN:
            assert self._opened_at is not None
            if (time.monotonic() - self._opened_at) >= self.recovery_timeout_s:
                self.health.circuit_state = CircuitState.HALF_OPEN
            else:
                raise IngestError(
                    f"Circuit breaker OPEN for {self.source_id}",
                    details={"source_id": self.source_id},
                )

    def fetch_bytes(self, url: str) -> bytes:
        """Fetch raw bytes from url with retry/backoff and circuit breaker."""
        self._check_circuit()
        self.health.total_requests += 1
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                payload = self.transport(url, self.timeout_s)
                self.health.consecutive_failures = 0
                self.health.last_success_at = datetime.now(tz=UTC)
                self.health.circuit_state = CircuitState.CLOSED
                self._opened_at = None
                return payload
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < self.max_retries and self.backoff_base_s > 0:
                    time.sleep(self.backoff_base_s * (2**attempt))

        self.health.consecutive_failures += 1
        self.health.total_failures += 1
        self.health.last_failure_at = datetime.now(tz=UTC)
        self.health.last_error = str(last_exc)
        if self.health.consecutive_failures >= self.failure_threshold:
            self.health.circuit_state = CircuitState.OPEN
            self._opened_at = time.monotonic()

        raise IngestError(
            f"Failed to fetch {self.source_id} after {self.max_retries + 1} attempts: {last_exc}",
            details={"source_id": self.source_id, "url": url},
        ) from last_exc

    def make_provenance(
        self,
        *,
        observed_at: datetime | None = None,
        valid_time: datetime | None = None,
        kind: str = "observation",
        confidence: float = 1.0,
        notes: str = "",
    ) -> Provenance:
        return Provenance(
            source_id=self.source_id,
            retrieved_at=datetime.now(tz=UTC),
            observed_at=observed_at,
            valid_time=valid_time,
            kind=kind,
            licence=self.licence,
            confidence=confidence,
            notes=notes,
        )
