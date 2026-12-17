"""Shared utilities for idempotent data-source probe scripts."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))

from prithvi_core.config import load_yaml  # noqa: E402


def load_source_config(source_key: str) -> dict[str, Any]:
    """Load a data source entry from config/data_sources.yaml."""
    data = load_yaml(ROOT / "config" / "data_sources.yaml")
    sources = data.get("data_sources", {})
    entry = sources.get(source_key, {})
    return entry if isinstance(entry, dict) else {}


def build_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    parser.add_argument("--max-age-seconds", type=int, default=86400, help="Max acceptable data age")
    parser.add_argument("--dry-run", action="store_true", help="Validate config only without network I/O")
    return parser


def fetch_text(url: str, timeout: float) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "prithvi-probe/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.read().decode("utf-8", errors="replace")


def check_iso_age(iso_ts: str, max_age_seconds: int) -> tuple[bool, float]:
    parsed = dt.datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    age = (dt.datetime.now(dt.timezone.utc) - parsed).total_seconds()
    return age <= max_age_seconds, age


def run_json_probe(
    source_key: str,
    required_keys: tuple[str, ...],
    timestamp_key: str | None = None,
    argv: list[str] | None = None,
) -> int:
    args = build_parser(f"Probe {source_key} endpoint").parse_args(argv)
    cfg = load_source_config(source_key)
    url = cfg.get("endpoint") or cfg.get("url") or cfg.get("base_url")
    if not url:
        print(f"[SKIP] {source_key}: no endpoint/url configured in config/data_sources.yaml")
        return 0
    if args.dry_run:
        print(f"[OK] {source_key}: dry-run config valid (url={url})")
        return 0

    try:
        raw = fetch_text(str(url), timeout=args.timeout)
        payload = json.loads(raw)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[FAIL] {source_key}: {exc}")
        return 1

    if not isinstance(payload, dict):
        print(f"[FAIL] {source_key}: expected JSON object, got {type(payload).__name__}")
        return 1

    missing = [k for k in required_keys if k not in payload]
    if missing:
        print(f"[FAIL] {source_key}: missing schema keys {missing}")
        return 1

    if timestamp_key and timestamp_key in payload:
        ok, age = check_iso_age(str(payload[timestamp_key]), args.max_age_seconds)
        if not ok:
            print(f"[FAIL] {source_key}: data age {age:.0f}s exceeds {args.max_age_seconds}s")
            return 1

    print(f"[OK] {source_key}: reachable, schema valid")
    return 0
