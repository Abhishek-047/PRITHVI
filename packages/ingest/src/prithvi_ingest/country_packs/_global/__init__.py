"""Global fallback country pack."""

from __future__ import annotations

from prithvi_ingest.country_packs import CountryPack

PACK = CountryPack(
    code="_global",
    name="Global Fallback",
    timezone="UTC",
    emergency_number="112",
    languages=("en",),
    number_format="en-US",
    data_sources=(
        "copernicus_dem",
        "stac_sentinel",
        "osm_overpass",
        "open_meteo",
        "worldpop",
        "nasa_firms",
    ),
    metadata={"fallback": True},
)
