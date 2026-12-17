#!/usr/bin/env python3
"""Idempotent probe for STAC (Sentinel / Copernicus DEM) endpoint."""

from __future__ import annotations

import sys

from _common import run_json_probe


def main() -> int:
    return run_json_probe("stac", required_keys=("type", "links"))


if __name__ == "__main__":
    sys.exit(main())
