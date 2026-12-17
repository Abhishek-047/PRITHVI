"""Geographic validation and automatic UTM zone selection."""

from __future__ import annotations

import math
from dataclasses import dataclass

from prithvi_core.errors import GeoError


@dataclass(frozen=True)
class UtmZone:
    """Selected UTM or polar UPS projection."""

    zone: int | None
    hemisphere: str
    epsg: int
    is_polar: bool
    label: str


def validate_wgs84(lon: float, lat: float) -> tuple[float, float]:
    """Validate that (lon, lat) are finite WGS84 coordinates."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise GeoError("Coordinates must be finite", details={"lon": lon, "lat": lat})
    if not (-180.0 <= lon <= 180.0):
        raise GeoError(
            f"Longitude {lon} out of WGS84 bounds [-180, 180]",
            details={"lon": lon, "lat": lat},
        )
    if not (-90.0 <= lat <= 90.0):
        raise GeoError(
            f"Latitude {lat} out of WGS84 bounds [-90, 90]",
            details={"lon": lon, "lat": lat},
        )
    return float(lon), float(lat)


def normalize_lon(lon: float) -> float:
    """Normalize any finite longitude into [-180.0, 180.0] (antimeridian-safe)."""
    if not math.isfinite(lon):
        raise GeoError("Longitude must be finite", details={"lon": lon})
    wrapped = ((lon + 180.0) % 360.0) - 180.0
    if wrapped == -180.0 and lon > 0:
        return 180.0
    return wrapped


def select_utm_zone(lon: float, lat: float) -> UtmZone:
    """Select the local UTM zone (or UPS for polar regions) for a WGS84 point."""
    lon, lat = validate_wgs84(lon, lat)

    if lat >= 84.0:
        return UtmZone(zone=None, hemisphere="N", epsg=32661, is_polar=True, label="UPS_N")
    if lat <= -80.0:
        return UtmZone(zone=None, hemisphere="S", epsg=32761, is_polar=True, label="UPS_S")

    # Handle antimeridian boundary lon == 180.0 -> zone 60
    zone = 60 if lon == 180.0 else int((lon + 180.0) // 6.0) + 1

    # Norway / Svalbard special UTM zones
    if 56.0 <= lat < 64.0 and 3.0 <= lon < 12.0:
        zone = 32
    elif 72.0 <= lat < 84.0:
        if 0.0 <= lon < 9.0:
            zone = 31
        elif 9.0 <= lon < 21.0:
            zone = 33
        elif 21.0 <= lon < 33.0:
            zone = 35
        elif 33.0 <= lon < 42.0:
            zone = 37

    hemisphere = "N" if lat >= 0.0 else "S"
    epsg = (32600 if hemisphere == "N" else 32700) + zone
    return UtmZone(
        zone=zone,
        hemisphere=hemisphere,
        epsg=epsg,
        is_polar=False,
        label=f"{zone}{hemisphere}",
    )
