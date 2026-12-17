"""India (IN) country pack."""

from __future__ import annotations

from prithvi_ingest.country_packs import CountryPack


def format_indian_number(value: int | float) -> str:
    """Format an integer/float using the Indian numbering system (lakh/crore)."""
    neg = value < 0
    num_str = f"{abs(int(round(value)))}"
    if len(num_str) <= 3:
        out = num_str
    else:
        last3 = num_str[-3:]
        rest = num_str[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        out = ",".join(reversed(groups)) + "," + last3
    return f"-{out}" if neg else out


PACK = CountryPack(
    code="in",
    name="India",
    timezone="Asia/Kolkata",
    emergency_number="112",
    languages=("en", "hi", "ta"),
    number_format="en-IN",
    data_sources=(
        "imd_weather",
        "ndma_sachet_cap",
        "datameet_boundaries",
        "copernicus_dem",
        "stac_sentinel",
        "osm_overpass",
        "open_meteo",
    ),
    metadata={"ist_offset": "+05:30"},
)
