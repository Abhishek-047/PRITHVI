#!/usr/bin/env python3
"""Idempotent probe for OSM Overpass endpoint."""

from __future__ import annotations

import sys

from _common import run_json_probe


def main() -> int:
    return run_json_probe("osm", required_keys=("elements",))


if __name__ == "__main__":
    sys.exit(main())
