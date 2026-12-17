"""OSM Overpass adapter for roads, rail, and critical facilities."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import IngestError
from prithvi_ingest.base import BaseAdapter, IngestResult


@dataclass
class OsmAdapter(BaseAdapter):
    """Adapter for Overpass API JSON responses."""

    source_id: str = "osm_overpass"
    licence: str = "ODbL-1.0"

    def parse_payload(self, raw: bytes) -> IngestResult:
        try:
            data: dict[str, Any] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IngestError(f"Invalid OSM JSON: {exc}") from exc

        if not isinstance(data.get("elements"), list):
            raise IngestError("OSM payload missing elements list")

        prov = self.make_provenance(observed_at=datetime.now(tz=UTC), kind="static")
        return IngestResult(data=data, provenance=prov)

    def fetch_overpass(self, endpoint_url: str) -> IngestResult:
        raw = self.fetch_bytes(endpoint_url)
        return self.parse_payload(raw)
