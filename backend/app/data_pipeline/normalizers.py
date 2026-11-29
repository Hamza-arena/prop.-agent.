"""Pakistan-specific domain normalizers: PKR currency, area units, property types."""

import re
from typing import Literal

PropertyType = Literal["house", "plot", "apartment"]
AreaUnit = Literal["marla", "kanal", "sqft", "sqyd"]

_PKR_PATTERN = re.compile(
    r"^(?:pkr|rs\.?|rupees?)?\s*([0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)\s*"
    r"(crore|crores|cr|lakh|lakhs|lac|lacs|thousand|k)?\s*$",
    re.IGNORECASE,
)

_AREA_PATTERN = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(marla|marlas|m|kanal|kanals|k|sq\.?\s*ft|sqft|square\s*feet|sq\.?\s*yd|sqyd|gaz|square\s*yards?)?\s*$",
    re.IGNORECASE,
)


def parse_pkr_amount(value: int | float | str) -> int:
    """Parse PKR amount into integer rupees.

    Supports: 20000000, "20,000,000", "2 crore", "2.5 cr", "85 lakh", "85 lac", "500k".
    """
    if isinstance(value, int):
        if value < 0:
            raise ValueError("PKR amount cannot be negative")
        return value
    if isinstance(value, float):
        if value < 0:
            raise ValueError("PKR amount cannot be negative")
        return int(round(value))

    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Empty PKR amount")

    match = _PKR_PATTERN.match(cleaned)
    if not match:
        raise ValueError(f"Unrecognized PKR amount format: {value!r}")

    num_str, unit = match.groups()
    num = float(num_str.replace(",", ""))
    if num < 0:
        raise ValueError("PKR amount cannot be negative")

    multiplier = 1
    if unit:
        u = unit.lower()
        if u in {"crore", "crores", "cr"}:
            multiplier = 10_000_000
        elif u in {"lakh", "lakhs", "lac", "lacs"}:
            multiplier = 100_000
        elif u in {"thousand", "k"}:
            multiplier = 1_000

    return int(round(num * multiplier))


def format_pkr(amount_pkr: int) -> str:
    """Format integer PKR rupees with Crore/Lakh notation."""
    if amount_pkr >= 10_000_000:
        return f"PKR {amount_pkr / 10_000_000:.2f} Crore"
    if amount_pkr >= 100_000:
        return f"PKR {amount_pkr / 100_000:.2f} Lakh"
    return f"PKR {amount_pkr:,}"


def normalize_area_unit(unit: str) -> AreaUnit:
    """Normalize raw area unit string to canonical unit."""
    u = re.sub(r"[\s.]+", "", unit.strip().lower())
    if u in {"marla", "marlas", "m"}:
        return "marla"
    if u in {"kanal", "kanals", "k"}:
        return "kanal"
    if u in {"sqft", "squarefeet", "squarefoot", "sf"}:
        return "sqft"
    if u in {"sqyd", "squareyard", "squareyards", "gaz", "yards", "yard"}:
        return "sqyd"
    raise ValueError(f"Unsupported area unit: {unit!r}")


def normalize_area_sqft(
    value: float | int | str,
    unit: str | None = None,
    *,
    marla_sqft: float = 272.25,
    kanal_marlas: int = 20,
) -> tuple[float, float, AreaUnit]:
    """Convert an area value + unit to (area_sqft, original_value, canonical_unit).

    Uses society-configurable `marla_sqft` (default 272.25 sq ft).
    """
    if isinstance(value, str):
        match = _AREA_PATTERN.match(value)
        if not match:
            raise ValueError(f"Unrecognized area format: {value!r}")
        num_str, parsed_unit = match.groups()
        numeric_val = float(num_str)
        effective_unit = unit or parsed_unit
        if not effective_unit:
            raise ValueError(f"Missing area unit for value: {value!r}")
    else:
        numeric_val = float(value)
        if not unit:
            raise ValueError("Area unit must be provided for numeric area values")
        effective_unit = unit

    if numeric_val <= 0:
        raise ValueError("Area value must be positive")

    canon_unit = normalize_area_unit(effective_unit)
    if canon_unit == "marla":
        sqft = numeric_val * marla_sqft
    elif canon_unit == "kanal":
        sqft = numeric_val * kanal_marlas * marla_sqft
    elif canon_unit == "sqyd":
        sqft = numeric_val * 9.0
    else:
        sqft = numeric_val

    return round(sqft, 2), numeric_val, canon_unit


def normalize_property_type(raw: str) -> PropertyType:
    """Normalize residential property type taxonomy (house, plot, apartment)."""
    cleaned = raw.strip().lower()
    if cleaned in {"house", "home", "ghar", "kothi", "villa", "bungalow", "portion"}:
        return "house"
    if cleaned in {"plot", "residential plot", "file", "zameen"}:
        return "plot"
    if cleaned in {"apartment", "flat", "penthouse", "studio"}:
        return "apartment"
    raise ValueError(f"Unsupported property type: {raw!r}")


def parse_optional_int(raw: int | float | str | None) -> int | None:
    """Parse bedrooms/bathrooms count safely."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        val = int(raw)
        return val if val >= 0 else None
    match = re.search(r"\d+", str(raw))
    if not match:
        return None
    return int(match.group(0))
