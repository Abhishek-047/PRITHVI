#!/usr/bin/env python3
"""Verify that runtime code does not hardcode values that belong in config/."""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_ALLOWLIST = ROOT / "config" / "hardcode_allowlist.txt"
EXTENSIONS = {".py", ".ts", ".tsx"}
EXCLUDED_PARTS = {"node_modules", "__pycache__", ".venv", "dist", "build"}

FORBIDDEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "Hardcoded AWS access key (AKIA)"),
    (re.compile(r"(?<![\d.])\d{12}(?![\d.])"), "Hardcoded 12-digit AWS account ID"),
    (re.compile(r"https?://(?!localhost|127\.0\.0\.1)[a-zA-Z0-9.-]+"), "Hardcoded external URL"),
    (re.compile(r"(?:s3://|arn:aws:s3:::)[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]"), "Hardcoded S3 bucket name/URI"),
    (
        re.compile(r"(?i)\b(?:lat|latitude|lon|lng|longitude)\s*[:=]\s*-?\d+\.\d+"),
        "Hardcoded lat/lon literal",
    ),
]


def load_allowlist(allowlist_path: pathlib.Path) -> list[tuple[str, str]]:
    """Load (rel_path_or_wildcard, substring) entries from allowlist file."""
    if not allowlist_path.exists():
        return []
    entries: list[tuple[str, str]] = []
    for raw_line in allowlist_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if "::" in line:
            rel_path, needle = line.split("::", 1)
            entries.append((rel_path.strip(), needle.strip()))
        else:
            entries.append(("*", line))
    return entries


def is_allowlisted(rel_path: str, line: str, allowlist: list[tuple[str, str]]) -> bool:
    """Return True if the line matches an allowlist entry for rel_path."""
    for entry_path, needle in allowlist:
        if entry_path in ("*", rel_path) and needle in line:
            return True
    return False


def scan_files(
    root: pathlib.Path = ROOT,
    allowlist_path: pathlib.Path | None = DEFAULT_ALLOWLIST,
) -> list[str]:
    """Scan packages/ and apps/ src/ files for hardcoded secrets, URLs, buckets, or coordinates."""
    allowlist = load_allowlist(allowlist_path) if allowlist_path else []
    scan_dirs = [root / "packages", root / "apps"]
    violations: list[str] = []

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for path in sorted(scan_dir.rglob("*")):
            if not path.is_file() or path.suffix not in EXTENSIONS:
                continue
            if any(part in EXCLUDED_PARTS for part in path.parts):
                continue
            rel = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if stripped.startswith(("#", "//", "*")):
                    continue
                if is_allowlisted(rel, line, allowlist):
                    continue
                for pattern, message in FORBIDDEN_PATTERNS:
                    if pattern.search(line):
                        violations.append(f"{rel}:{idx}: {message}: {stripped}")
    return violations


def main() -> int:
    violations = scan_files(ROOT, DEFAULT_ALLOWLIST)
    if violations:
        print("Hardcode check failed:")
        for v in violations:
            print(f"  {v}")
        return 1

    print("No hardcoded configuration violations found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
