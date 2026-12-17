"""Config-driven registry for PRITHVI hazard engines."""

from __future__ import annotations

import pathlib
from typing import Any

from prithvi_core.config import load_yaml

from prithvi_hazards.base import HazardEngine


class HazardRegistry:
    """Registry that maps hazard IDs from config/hazards.yaml to HazardEngine instances."""

    def __init__(self, config_path: pathlib.Path | str | None = None) -> None:
        root = pathlib.Path(__file__).resolve().parents[4]
        self._config_path = pathlib.Path(config_path) if config_path else root / "config" / "hazards.yaml"
        self._engines: dict[str, HazardEngine] = {}
        self._config: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        if self._config_path.exists():
            data = load_yaml(self._config_path)
            self._config = data.get("hazards", {})
        else:
            self._config = {}

    @property
    def supported_hazards(self) -> list[str]:
        supported = self._config.get("supported", [])
        return list(supported) if isinstance(supported, list) else []

    @property
    def weights(self) -> dict[str, float]:
        raw = self._config.get("weights", {})
        return {str(k): float(v) for k, v in raw.items()} if isinstance(raw, dict) else {}

    def register(self, engine: HazardEngine) -> None:
        self._engines[engine.id] = engine

    def get(self, hazard_id: str) -> HazardEngine:
        if hazard_id not in self._engines:
            raise KeyError(f"Hazard engine '{hazard_id}' is not registered")
        return self._engines[hazard_id]

    def list_registered(self) -> list[str]:
        return sorted(self._engines.keys())
