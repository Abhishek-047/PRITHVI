"""Error hierarchy for PRITHVI."""

from __future__ import annotations

from typing import Any


class PrithviError(Exception):
    """Base exception for all PRITHVI errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "PRITHVI_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


class ConfigError(PrithviError):
    """Raised when configuration loading or validation fails."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="CONFIG_ERROR", details=details)


class ValidationError(PrithviError):
    """Raised when input or domain data fails validation."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "VALIDATION_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)


class GeoError(ValidationError):
    """Raised when geographic coordinates or projections are invalid."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="GEO_ERROR", details=details)


class ProvenanceError(ValidationError):
    """Raised when provenance metadata is invalid or incomplete."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="PROVENANCE_ERROR", details=details)


class IngestError(PrithviError):
    """Raised when data ingestion from an external source fails."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="INGEST_ERROR", details=details)


class ModelError(PrithviError):
    """Raised when hazard or ML model execution fails."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="MODEL_ERROR", details=details)
