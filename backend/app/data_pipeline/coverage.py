"""Market coverage indicator report across areas, property types, and price bands."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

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


def compute_coverage_report(db: Session, *, stale_days: int = 30) -> dict[str, Any]:
    """Generate structured market coverage report using SQL aggregates."""
    cutoff = datetime.now(UTC) - timedelta(days=stale_days)

    totals_row = db.execute(
        select(
            func.count(Property.id),
            func.coalesce(func.sum(case((Property.last_updated < cutoff, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Property.is_synthetic.is_(True), 1), else_=0)), 0),
        )
    ).one()
    total = int(totals_row[0] or 0)
    stale_total = int(totals_row[1] or 0)
    synthetic_total = int(totals_row[2] or 0)

    band_expr = case(
        (Property.price_pkr < 15_000_000, "< 1.5 Crore"),
        (Property.price_pkr < 35_000_000, "1.5 - 3.5 Crore"),
        (Property.price_pkr < 75_000_000, "3.5 - 7.5 Crore"),
        else_="7.5 Crore+",
    )
    by_price_band = {
        str(band): int(cnt)
        for band, cnt in db.execute(select(band_expr, func.count(Property.id)).group_by(band_expr)).all()
    }

    grouped_rows = db.execute(
        select(
            Location.society,
            Location.phase,
            Location.canonical_code,
            Property.property_type,
            func.count(Property.id),
            func.coalesce(func.sum(case((Property.is_canonical.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(case((Property.last_updated < cutoff, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Property.is_outlier.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(case((Property.is_synthetic.is_(True), 1), else_=0)), 0),
        )
        .outerjoin(Location, Property.location_id == Location.id)
        .group_by(Location.society, Location.phase, Location.canonical_code, Property.property_type)
        .order_by(Location.society, Location.phase, Property.property_type)
    ).all()

    buckets: list[dict[str, Any]] = []
    for society, phase, canon_code, ptype, tot, canon, stale, outlier, synth in grouped_rows:
        area_name = f"{society} {phase or ''}".strip() if society else "Unresolved"
        c_count = int(canon or 0)
        level = "high" if c_count >= 40 else ("medium" if c_count >= 15 else "low")
        buckets.append(
            {
                "area": area_name,
                "canonical_code": canon_code or "UNRESOLVED",
                "property_type": ptype,
                "total_count": int(tot or 0),
                "canonical_count": c_count,
                "stale_count": int(stale or 0),
                "outlier_count": int(outlier or 0),
                "synthetic_count": int(synth or 0),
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
