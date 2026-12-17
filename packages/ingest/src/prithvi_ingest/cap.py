"""Generic CAP (Common Alerting Protocol) XML/JSON alert adapter."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from prithvi_core.errors import IngestError
from prithvi_ingest.base import BaseAdapter, IngestResult


@dataclass
class CapAdapter(BaseAdapter):
    """Adapter for CAP 1.2 XML or JSON alert feeds."""

    source_id: str = "cap_alerts"
    licence: str = "Public-Domain"

    def parse_payload(self, raw: bytes) -> IngestResult:
        text = raw.decode("utf-8", errors="replace").strip()
        if text.startswith("{") or text.startswith("["):
            return self._parse_json(text)
        if text.startswith("<"):
            return self._parse_xml(text)
        raise IngestError("CAP payload is neither JSON nor XML")

    def _parse_json(self, text: str) -> IngestResult:
        try:
            data: dict[str, Any] = json.loads(text)
        except json.JSONDecodeError as exc:
            raise IngestError(f"Invalid CAP JSON: {exc}") from exc
        if "identifier" not in data and "alerts" not in data:
            raise IngestError("CAP JSON missing identifier or alerts")
        prov = self.make_provenance(observed_at=datetime.now(tz=UTC), kind="observation")
        return IngestResult(data=data, provenance=prov)

    def _parse_xml(self, text: str) -> IngestResult:
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise IngestError(f"Invalid CAP XML: {exc}") from exc

        def _find_text(tag: str) -> str | None:
            for elem in root.iter():
                if elem.tag.split("}")[-1] == tag and elem.text:
                    return elem.text.strip()
            return None

        identifier = _find_text("identifier")
        if not identifier:
            raise IngestError("CAP XML missing <identifier>")

        sent = _find_text("sent")
        observed_at = datetime.now(tz=UTC)
        if sent:
            observed_at = datetime.fromisoformat(sent.replace("Z", "+00:00"))

        parsed = {
            "identifier": identifier,
            "sender": _find_text("sender"),
            "sent": sent,
            "status": _find_text("status"),
            "msgType": _find_text("msgType"),
            "event": _find_text("event"),
            "severity": _find_text("severity"),
            "headline": _find_text("headline"),
        }
        prov = self.make_provenance(observed_at=observed_at, kind="observation")
        return IngestResult(data=parsed, provenance=prov)

    def fetch_alerts(self, feed_url: str) -> IngestResult:
        raw = self.fetch_bytes(feed_url)
        return self.parse_payload(raw)
