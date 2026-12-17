#!/usr/bin/env python3
"""Idempotent probe for Open-Meteo weather endpoint."""

from __future__ import annotations

import sys

from _common import run_json_probe


def main() -> int:
    return run_json_probe("weather", required_keys=("latitude", "longitude"))


if __name__ == "__main__":
    sys.exit(main())
