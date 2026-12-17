"""Unit tests for scripts/check_no_hardcode.py."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_no_hardcode  # noqa: E402


class TestCheckNoHardcode(unittest.TestCase):
    def _make_tree(self, tmp: str, rel_file: str, content: str, allowlist: str = "") -> tuple[pathlib.Path, pathlib.Path]:
        root = pathlib.Path(tmp)
        target = root / rel_file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        allow_path = root / "config" / "hardcode_allowlist.txt"
        allow_path.parent.mkdir(parents=True, exist_ok=True)
        allow_path.write_text(allowlist, encoding="utf-8")
        return root, allow_path

    def test_clean_file_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, allow = self._make_tree(tmp, "packages/core/src/ok.py", "URL = 'http://localhost:8000'\n")
            self.assertEqual(check_no_hardcode.scan_files(root, allow), [])

    def test_detects_akia_account_url_bucket_latlon(self) -> None:
        sample = "\n".join(
            [
                "KEY = 'AKIAIOSFODNN7EXAMPLE'",
                "ACCT = '123456789012'",
                "URL = 'https://api.example.com/v1'",
                "BUCKET = 's3://my-prithvi-bucket'",
                "lat = 30.3165",
                "lon = 78.0322",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root, allow = self._make_tree(tmp, "packages/core/src/bad.py", sample)
            violations = check_no_hardcode.scan_files(root, allow)
            self.assertEqual(len(violations), 6)

    def test_allowlist_suppresses_justified_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, allow = self._make_tree(
                tmp,
                "packages/core/src/allowed.py",
                "URL = 'https://api.example.com/v1'\n",
                "packages/core/src/allowed.py::https://api.example.com/v1  # justified test\n",
            )
            self.assertEqual(check_no_hardcode.scan_files(root, allow), [])


if __name__ == "__main__":
    unittest.main()
