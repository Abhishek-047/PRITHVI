"""Storage abstraction for local filesystem and S3."""

from __future__ import annotations

import pathlib
from abc import ABC, abstractmethod

from prithvi_core.errors import ConfigError


class StorageBackend(ABC):
    """Abstract storage backend for PRITHVI artifacts."""

    @abstractmethod
    def read_bytes(self, key: str) -> bytes:
        """Read raw bytes for a storage key."""

    @abstractmethod
    def write_bytes(self, key: str, data: bytes) -> str:
        """Write raw bytes and return the resolved URI/path."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if key exists."""

    @abstractmethod
    def list_keys(self, prefix: str = "") -> list[str]:
        """List keys matching prefix."""


class LocalStorage(StorageBackend):
    """Local filesystem storage backend."""

    def __init__(self, root: pathlib.Path | str) -> None:
        self.root = pathlib.Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> pathlib.Path:
        rel = key.lstrip("/")
        target = (self.root / rel).resolve()
        if not str(target).startswith(str(self.root)):
            raise ConfigError(f"Path traversal blocked for key: {key!r}")
        return target

    def read_bytes(self, key: str) -> bytes:
        path = self._resolve(key)
        if not path.exists():
            raise FileNotFoundError(f"Storage key not found: {key}")
        return path.read_bytes()

    def write_bytes(self, key: str, data: bytes) -> str:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    def list_keys(self, prefix: str = "") -> list[str]:
        base = self._resolve(prefix) if prefix else self.root
        if not base.exists():
            return []
        return sorted(
            str(p.relative_to(self.root)) for p in base.rglob("*") if p.is_file()
        )


class S3Storage(StorageBackend):
    """Amazon S3 storage backend (requires boto3)."""

    def __init__(self, bucket: str, prefix: str = "") -> None:
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        try:
            import boto3  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ConfigError("boto3 is required for S3Storage") from exc
        self._client = boto3.client("s3")

    def _key(self, key: str) -> str:
        clean = key.lstrip("/")
        return f"{self.prefix}/{clean}" if self.prefix else clean

    def read_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket, Key=self._key(key))
        return bytes(resp["Body"].read())

    def write_bytes(self, key: str, data: bytes) -> str:
        full_key = self._key(key)
        self._client.put_object(Bucket=self.bucket, Key=full_key, Body=data)
        return f"s3://{self.bucket}/{full_key}"

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except Exception:
            return False

    def list_keys(self, prefix: str = "") -> list[str]:
        full_prefix = self._key(prefix)
        resp = self._client.list_objects_v2(Bucket=self.bucket, Prefix=full_prefix)
        return [obj["Key"] for obj in resp.get("Contents", [])]
