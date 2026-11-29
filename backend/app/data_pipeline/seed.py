"""Reproducible synthetic Lahore residential dataset generator (labelled is_synthetic=True)."""

import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.disclaimers import ILLUSTRATIVE_DATA_NOTICE
from app.data_pipeline.pipeline import ingest_listings
from app.db.models.analytics import CostProfile
from app.db.models.auth import Role
from app.db.models.listings import DataSource
from app.db.session import get_session_factory
from app.geo.resolver import LocationResolver

# Realistic illustrative PKR per sqft baselines by Lahore society (sale)
_AREA_PRICE_PER_SQFT: dict[str, tuple[int, int]] = {
    "LHR-DHA-P6": (21000, 32000),
    "LHR-DHA-P5": (23000, 34000),
    "LHR-DHA-P1": (20000, 30000),
    "LHR-DHA-P8": (18000, 27000),
    "LHR-GULBERG-3": (24000, 38000),
    "LHR-MODEL-TOWN": (22000, 34000),
    "LHR-JOHAR-TOWN": (14000, 21000),
    "LHR-BAHRIA-MAIN": (11000, 17500),
    "LHR-WAPDA-TOWN": (12500, 18500),
    "LHR-LAKE-CITY": (10500, 16500),
}

_SIZE_OPTIONS: dict[str, list[tuple[float, str]]] = {
    "house": [(5, "marla"), (10, "marla"), (1, "kanal"), (2, "kanal")],
    "plot": [(5, "marla"), (10, "marla"), (1, "kanal")],
    "apartment": [(1100, "sqft"), (1600, "sqft"), (2200, "sqft")],
}


def generate_synthetic_lahore_listings(
    *,
    count: int = 2000,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Generate deterministic, realistic synthetic Lahore listings with injected duplicates/outliers."""
    rng = random.Random(seed)
    resolver = LocationResolver.from_json()
    specs = resolver.specs
    now = datetime(2026, 11, 1, 12, 0, 0, tzinfo=UTC)

    records: list[dict[str, Any]] = []
    # Reserve ~40 records for explicit duplicates & ~20 for price outliers
    base_count = max(count - 60, 10)

    for i in range(base_count):
        spec = specs[i % len(specs)]
        ptype = rng.choices(["house", "plot", "apartment"], weights=[0.50, 0.35, 0.15])[0]
        purpose = rng.choices(["sale", "rent"], weights=[0.85, 0.15])[0]
        area_val, area_unit = rng.choice(_SIZE_OPTIONS[ptype])

        if area_unit == "marla":
            sqft = area_val * spec.marla_sqft
        elif area_unit == "kanal":
            sqft = area_val * 20 * spec.marla_sqft
        else:
            sqft = area_val

        low_ppsf, high_ppsf = _AREA_PRICE_PER_SQFT.get(spec.canonical_code, (14000, 22000))
        ppsf = rng.uniform(low_ppsf, high_ppsf)
        if ptype == "plot":
            ppsf *= 0.68
        elif ptype == "apartment":
            ppsf *= 0.90

        if purpose == "sale":
            price_pkr = int(round((sqft * ppsf) / 50_000) * 50_000)
        else:
            # Monthly rent ~ 0.35% - 0.50% of sale value
            monthly_rate = rng.uniform(0.0035, 0.0050)
            price_pkr = int(round((sqft * ppsf * monthly_rate) / 5_000) * 5_000)

        beds = None if ptype == "plot" else (3 if area_val <= 5 else (5 if area_val <= 15 else 6))
        baths = None if ptype == "plot" else (beds + 1 if beds else 2)
        days_ago = rng.randint(0, 45)
        observed_at = (now - timedelta(days=days_ago)).isoformat()
        alias = rng.choice(spec.aliases) if spec.aliases else f"{spec.society} {spec.city}"

        records.append(
            {
                "external_id": f"SYN-LHR-{i + 1:05d}",
                "title": f"{area_val:g} {area_unit.title()} {ptype.title()} for {purpose.title()} in {spec.society} {spec.phase or ''}".strip(),
                "description": (
                    f"[{ILLUSTRATIVE_DATA_NOTICE}] Well-located {ptype} in {alias}. "
                    f"Near main boulevard, parks, and schools."
                ),
                "property_type": ptype,
                "purpose": purpose,
                "price": price_pkr,
                "area_value": area_val,
                "area_unit": area_unit,
                "location": alias,
                "bedrooms": beds,
                "bathrooms": baths,
                "latitude": round(spec.latitude + rng.uniform(-0.006, 0.006), 6),
                "longitude": round(spec.longitude + rng.uniform(-0.006, 0.006), 6),
                "observed_at": observed_at,
            }
        )

    # Inject realistic duplicate pairs (same property posted with minor wording/price variation)
    for k in range(min(40, len(records))):
        orig = dict(records[k])
        orig["external_id"] = f"SYN-DUP-{k + 1:04d}"
        orig["title"] = f"{orig['title']} - Urgent"
        orig["price"] = int(round(orig["price"] * 1.01))
        records.append(orig)

    # Inject price outliers for anomaly/outlier pipeline verification
    for m in range(min(20, len(records))):
        outlier = dict(records[m * 5])
        outlier["external_id"] = f"SYN-OUT-{m + 1:04d}"
        outlier["price"] = int(outlier["price"] * 3.2)
        outlier["title"] = f"Luxury Corner {outlier['title']}"
        records.append(outlier)

    return records


def seed_database(db: Session, *, count: int = 2000, seed: int = 42) -> dict[str, int]:
    """Seed roles, default cost profile, synthetic data source, and Lahore listings."""
    for role_name in ("user", "agent", "admin"):
        if not db.scalar(select(Role).where(Role.name == role_name)):
            db.add(Role(name=role_name, description=f"{role_name.title()} role"))

    if not db.scalar(select(CostProfile)):
        db.add(
            CostProfile(
                name="Punjab Standard Residential (Placeholder)",
                province="Punjab",
                stamp_duty_pct=2.0,
                cvt_pct=1.0,
                withholding_tax_pct=3.0,
                registration_fee_pct=1.0,
                agent_commission_pct=1.0,
                is_placeholder=True,
            )
        )

    source = db.scalar(select(DataSource).where(DataSource.name == "Synthetic Lahore Generator"))
    if source is None:
        source = DataSource(
            name="Synthetic Lahore Generator",
            source_type="synthetic",
            license_terms_note=f"{ILLUSTRATIVE_DATA_NOTICE}. Seeded synthetic dataset for research/demo.",
            terms_acknowledged=True,
            reliability_score=0.60,
            is_enabled=True,
        )
        db.add(source)
        db.flush()

    records = generate_synthetic_lahore_listings(count=count, seed=seed)
    job = ingest_listings(db, records, source=source, is_synthetic=True)
    db.commit()
    return {
        "total": job.total_records,
        "accepted": job.accepted_records,
        "flagged": job.flagged_records,
        "rejected": job.rejected_records,
    }


def main() -> None:
    factory = get_session_factory()
    with factory() as db:
        summary = seed_database(db)
        print(f"Seed complete: {summary}")


if __name__ == "__main__":
    main()
