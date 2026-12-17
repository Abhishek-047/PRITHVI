"""STAC adapter for Sentinel-1/2 and Copernicus DEM."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import IngestError
from prithvi_ingest.base import BaseAdapter, IngestResult


@dataclass
class StacAdapter(BaseAdapter):
    """Adapter for STAC ItemCollection responses (Sentinel-1/2, Copernicus DEM)."""

    source_id: str = "stac_copernicus"
    licence: str = "Copernicus-Open"

    def parse_payload(self, raw: bytes) -> IngestResult:
        try:
            data: dict[str, Any] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IngestError(f"Invalid STAC JSON: {exc}") from exc

        if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
            raise IngestError("STAC payload must be a FeatureCollection with features list")

        observed_at: datetime | None = None
        if data["features"]:
            dt_str = data["features"][0].get("properties", {}).get("datetime")
            if isinstance(dt_str, str):
                observed_at = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))

        prov = self.make_provenance(
            observed_at=observed_at or datetime.now(tz=UTC),
            kind="observation",
        )
        return IngestResult(data=data, provenance=prov)

    def fetch_items(self, search_url: str) -> IngestResult:
        raw = self.fetch_bytes(search_url)
        return self.parse_payload(raw)
