"""Typed configuration loader and validator for config/*.yaml."""

from __future__ import annotations

import pathlib
from dataclasses import dataclass
from typing import Any

from prithvi_core.errors import ConfigError

try:
    import yaml as _yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    _yaml = None


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val or val in ("null", "~"):
        return None
    if val == "true":
        return True
    if val == "false":
        return False
    if (val.startswith('"') and val.endswith('"')) or (
        val.startswith("'") and val.endswith("'")
    ):
        return val[1:-1]
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        return val


def _fallback_yaml_load(text: str) -> dict[str, Any]:
    """Minimal stdlib YAML subset parser for offline environments without PyYAML."""
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]

    for raw_line in text.splitlines():
        stripped = raw_line.split("#", 1)[0].rstrip()
        if not stripped.strip():
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        content = stripped.strip()

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()

        parent = stack[-1][1]

        if content.startswith("- "):
            item_val = _parse_scalar(content[2:])
            if isinstance(parent, list):
                parent.append(item_val)
            continue

        if ":" not in content:
            continue
        key, _, rest = content.partition(":")
        key = key.strip()
        rest = rest.strip()

        if rest:
            if isinstance(parent, dict):
                parent[key] = _parse_scalar(rest)
        else:
            # Look ahead is not needed if we default to dict, and convert to list on "- "
            container: Any = {}
            if isinstance(parent, dict):
                parent[key] = container
            stack.append((indent, container))

    # Convert empty/list-only dicts if needed; handle list items placed under dict
    return _normalize_lists(text)


def _normalize_lists(text: str) -> dict[str, Any]:
    """Parse YAML with proper list detection via two-pass line inspection."""
    lines: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        no_comment = raw_line.split("#", 1)[0].rstrip()
        if not no_comment.strip():
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        lines.append((indent, no_comment.strip()))

    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]

    for idx, (indent, content) in enumerate(lines):
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]

        if content.startswith("- "):
            if isinstance(parent, list):
                parent.append(_parse_scalar(content[2:]))
            continue

        key, _, rest = content.partition(":")
        key = key.strip()
        rest = rest.strip()
        if rest:
            if isinstance(parent, dict):
                parent[key] = _parse_scalar(rest)
        else:
            next_is_list = (
                idx + 1 < len(lines)
                and lines[idx + 1][0] > indent
                and lines[idx + 1][1].startswith("- ")
            )
            container: Any = [] if next_is_list else {}
            if isinstance(parent, dict):
                parent[key] = container
            stack.append((indent, container))

    return root


def load_yaml(path: pathlib.Path) -> dict[str, Any]:
    """Load a YAML file into a dictionary."""
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if _yaml is not None:
        loaded = _yaml.safe_load(text)
    else:
        loaded = _normalize_lists(text)
    if not isinstance(loaded, dict):
        raise ConfigError(f"Expected mapping at root of {path}")
    return loaded


@dataclass(frozen=True)
class RegionDefinition:
    name: str
    bbox: tuple[float, float, float, float]
    crs: str
    timezone: str


@dataclass(frozen=True)
class RegionsConfig:
    default_region: str
    definitions: dict[str, RegionDefinition]


@dataclass(frozen=True)
class HazardsConfig:
    supported: tuple[str, ...]
    weights: dict[str, float]


@dataclass(frozen=True)
class ThresholdsConfig:
    risk_levels: dict[str, float]
    max_slope_deg: float
    min_clearance_m: float


@dataclass(frozen=True)
class DeployConfig:
    environment: str
    api_host: str
    api_port: int
    web_port: int


@dataclass(frozen=True)
class PrithviConfig:
    regions: RegionsConfig
    hazards: HazardsConfig
    data_sources: dict[str, Any]
    thresholds: ThresholdsConfig
    ui: dict[str, Any]
    deploy: DeployConfig


def load_config(config_dir: pathlib.Path | str | None = None) -> PrithviConfig:
    """Load and validate all PRITHVI YAML configuration files."""
    if config_dir is None:
        base = pathlib.Path(__file__).resolve().parents[4] / "config"
    else:
        base = pathlib.Path(config_dir)

    regions_raw = load_yaml(base / "regions.yaml").get("regions", {})
    defs: dict[str, RegionDefinition] = {}
    for key, val in regions_raw.get("definitions", {}).items():
        bbox_list = val.get("bbox", [])
        if len(bbox_list) != 4:
            raise ConfigError(f"Region {key!r} bbox must have 4 elements")
        defs[key] = RegionDefinition(
            name=str(val["name"]),
            bbox=(
                float(bbox_list[0]),
                float(bbox_list[1]),
                float(bbox_list[2]),
                float(bbox_list[3]),
            ),
            crs=str(val["crs"]),
            timezone=str(val["timezone"]),
        )
    default_region = str(regions_raw.get("default_region", ""))
    if default_region not in defs:
        raise ConfigError(f"default_region {default_region!r} not in definitions")
    regions = RegionsConfig(default_region=default_region, definitions=defs)

    hazards_raw = load_yaml(base / "hazards.yaml").get("hazards", {})
    supported = tuple(str(h) for h in hazards_raw.get("supported", []))
    weights = {str(k): float(v) for k, v in hazards_raw.get("weights", {}).items()}
    if not supported:
        raise ConfigError("hazards.supported must not be empty")
    hazards = HazardsConfig(supported=supported, weights=weights)

    data_sources = load_yaml(base / "data_sources.yaml").get("data_sources", {})

    thresh_raw = load_yaml(base / "thresholds.yaml").get("thresholds", {})
    risk_levels = {str(k): float(v) for k, v in thresh_raw.get("risk_levels", {}).items()}
    safepath_raw = thresh_raw.get("safepath", {})
    thresholds = ThresholdsConfig(
        risk_levels=risk_levels,
        max_slope_deg=float(safepath_raw.get("max_slope_deg", 35.0)),
        min_clearance_m=float(safepath_raw.get("min_clearance_m", 50.0)),
    )

    ui = load_yaml(base / "ui.yaml").get("ui", {})

    deploy_raw = load_yaml(base / "deploy.yaml").get("deploy", {})
    api_raw = deploy_raw.get("api", {})
    web_raw = deploy_raw.get("web", {})
    deploy = DeployConfig(
        environment=str(deploy_raw.get("environment", "development")),
        api_host=str(api_raw.get("host", "0.0.0.0")),
        api_port=int(api_raw.get("port", 8000)),
        web_port=int(web_raw.get("port", 3000)),
    )

    return PrithviConfig(
        regions=regions,
        hazards=hazards,
        data_sources=data_sources,
        thresholds=thresholds,
        ui=ui,
        deploy=deploy,
    )
