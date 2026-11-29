"""Market coverage indicator report across areas, property types, and price bands."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data_pipeline.freshness import is_stale
from app.db.models.geo import Location
from app.db.models.listings import Property


@dataclass(frozen=True)
class CoverageBucket:
    area: str
    canonical_code: str
    property_type: str
    total_count: int
    canonical_count: int
    stale_count: int
    outlier_count: int
    synthetic_count: int
    coverage_level: str  # low | medium | high


def _price_band(price_pkr: int) -> str:
    if price_pkr < 15_000_000:
        return "< 1.5 Crore"
    if price_pkr < 35_000_000:
        return "1.5 - 3.5 Crore"
    if price_pkr < 75_000_000:
        return "3.5 - 7.5 Crore"
    return "7.5 Crore+"


def compute_coverage_report(db: Session, *, stale_days: int = 30) -> dict[str, Any]:
    """Generate structured market coverage report from persisted properties."""
    rows = db.execute(
        select(Property, Location)
        .outerjoin(Location, Property.location_id == Location.id)
    ).all()

    now = datetime.now(UTC)
    total = len(rows)
    stale_total = 0
    synthetic_total = 0
    by_area_type: dict[tuple[str, str, str], dict[str, int]] = {}
    by_price_band: dict[str, int] = {}

    for prop, loc in rows:
        area_name = f"{loc.society} {loc.phase or ''}".strip() if loc else "Unresolved"
        canon_code = loc.canonical_code if loc else "UNRESOLVED"
        key = (area_name, canon_code, prop.property_type)
        bucket = by_area_type.setdefault(
            key,
            {"total": 0, "canonical": 0, "stale": 0, "outlier": 0, "synthetic": 0},
        )
        bucket["total"] += 1
        if prop.is_canonical:
            bucket["canonical"] += 1
        if is_stale(prop.last_updated, threshold_days=stale_days, now=now):
            bucket["stale"] += 1
            stale_total += 1
        if prop.is_outlier:
            bucket["outlier"] += 1
        if prop.is_synthetic:
            bucket["synthetic"] += 1
            synthetic_total += 1

        band = _price_band(prop.price_pkr)
        by_price_band[band] = by_price_band.get(band, 0) + 1

    buckets: list[dict[str, Any]] = []
    for (area_name, canon_code, ptype), counts in sorted(by_area_type.items()):
        c_count = counts["canonical"]
        level = "high" if c_count >= 40 else ("medium" if c_count >= 15 else "low")
        buckets.append(
            {
                "area": area_name,
                "canonical_code": canon_code,
                "property_type": ptype,
                "total_count": counts["total"],
                "canonical_count": c_count,
                "stale_count": counts["stale"],
                "outlier_count": counts["outlier"],
                "synthetic_count": counts["synthetic"],
                "coverage_level": level,
            }
        )

    return {
        "total_properties": total,
        "stale_properties": stale_total,
        "synthetic_properties": synthetic_total,
        "has_synthetic_data": synthetic_total > 0,
        "price_bands": by_price_band,
        "areas": buckets,
    }
