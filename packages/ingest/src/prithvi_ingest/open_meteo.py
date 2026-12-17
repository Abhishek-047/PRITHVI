"""Open-Meteo weather and forecast adapter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import IngestError
from prithvi_core.geo import validate_wgs84
from prithvi_ingest.base import BaseAdapter, IngestResult


@dataclass
class OpenMeteoAdapter(BaseAdapter):
    """Adapter for Open-Meteo hourly/current weather forecasts."""

    source_id: str = "open_meteo"
    licence: str = "CC-BY-4.0"

    def parse_payload(self, raw: bytes) -> IngestResult:
        try:
            data: dict[str, Any] = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IngestError(f"Invalid Open-Meteo JSON: {exc}") from exc

        if "latitude" not in data or "longitude" not in data:
            raise IngestError("Open-Meteo payload missing latitude/longitude")

        validate_wgs84(float(data["longitude"]), float(data["latitude"]))
        observed_at = datetime.now(tz=UTC)
        current = data.get("current", {})
        if isinstance(current, dict) and isinstance(current.get("time"), str):
            observed_at = datetime.fromisoformat(current["time"].replace("Z", "+00:00"))

        prov = self.make_provenance(observed_at=observed_at, kind="forecast")
        return IngestResult(data=data, provenance=prov)

    def fetch_forecast(self, endpoint_url: str, lon: float, lat: float) -> IngestResult:
        validate_wgs84(lon, lat)
        sep = "&" if "?" in endpoint_url else "?"
        url = (
            f"{endpoint_url}{sep}latitude={lat}&longitude={lon}"
            "&hourly=precipitation,temperature_2m&current=temperature_2m,precipitation"
        )
        raw = self.fetch_bytes(url)
        return self.parse_payload(raw)
