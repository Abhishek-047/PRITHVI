"""Data source registry loading from config/data_sources.yaml."""

from __future__ import annotations

import pathlib
from dataclasses import dataclass
from typing import Any

from prithvi_core.config import load_yaml
from prithvi_core.errors import ConfigError


@dataclass(frozen=True)
class DataSourceConfig:
    """Configuration for a single external data source."""

    source_id: str
    provider: str
    raw: dict[str, Any]


class DataSourceRegistry:
    """Registry of configured data sources."""

    def __init__(self, sources: dict[str, DataSourceConfig]) -> None:
        self._sources = sources

    @classmethod
    def from_yaml(cls, path: pathlib.Path | str | None = None) -> DataSourceRegistry:
        if path is None:
            cfg_path = pathlib.Path(__file__).resolve().parents[4] / "config" / "data_sources.yaml"
        else:
            cfg_path = pathlib.Path(path)
        data = load_yaml(cfg_path).get("data_sources", {})
        if not isinstance(data, dict):
            raise ConfigError("data_sources must be a mapping")
        sources: dict[str, DataSourceConfig] = {}
        for source_id, entry in data.items():
            if not isinstance(entry, dict):
                raise ConfigError(f"data_sources.{source_id} must be a mapping")
            sources[source_id] = DataSourceConfig(
                source_id=str(source_id),
                provider=str(entry.get("provider", source_id)),
                raw=dict(entry),
            )
        return cls(sources)

    def get(self, source_id: str) -> DataSourceConfig:
        if source_id not in self._sources:
            raise ConfigError(f"Unknown data source: {source_id!r}")
        return self._sources[source_id]

    def list_sources(self) -> list[str]:
        return sorted(self._sources.keys())
