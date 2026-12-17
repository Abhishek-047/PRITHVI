#!/usr/bin/env python3
"""Idempotent probe for CAP (Common Alerting Protocol) endpoint."""

from __future__ import annotations

import sys

from _common import run_json_probe


def main() -> int:
    return run_json_probe("cap", required_keys=("alerts",), timestamp_key="updated")


if __name__ == "__main__":
    sys.exit(main())
