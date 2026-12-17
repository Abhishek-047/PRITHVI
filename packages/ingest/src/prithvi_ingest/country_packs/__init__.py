"""Plugin-style country pack discovery for PRITHVI."""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CountryPack:
    """Country-specific configuration, data sources, and localization."""

    code: str
    name: str
    timezone: str
    emergency_number: str
    languages: tuple[str, ...]
    number_format: str
    data_sources: tuple[str, ...]
    metadata: dict[str, Any]


def discover_packs() -> dict[str, CountryPack]:
    """Dynamically discover all country packs under prithvi_ingest.country_packs."""
    packs: dict[str, CountryPack] = {}
    for module_info in pkgutil.iter_modules(__path__):
        mod = importlib.import_module(f"{__name__}.{module_info.name}")
        pack = getattr(mod, "PACK", None)
        if isinstance(pack, CountryPack):
            packs[pack.code.lower()] = pack
    return packs


def get_pack(country_code: str) -> CountryPack:
    """Return the pack for country_code, falling back to _global."""
    packs = discover_packs()
    key = country_code.lower()
    if key in packs:
        return packs[key]
    return packs["_global"]
