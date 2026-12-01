"""Seed the database with cleaned real-estate listings from data/house_prices.csv."""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, insert, select

from app.db.models.geo import City, CitySetting
from app.db.models.listings import DataSource, Property
from app.db.session import get_session_factory

_BACKEND_CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "house_prices.csv"
_ROOT_CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "house_prices.csv"
DEFAULT_CSV_PATH = _BACKEND_CSV_PATH if _BACKEND_CSV_PATH.is_file() else _ROOT_CSV_PATH

CITY_PROVINCE_MAP = {
    "Islamabad": "Islamabad Capital Territory",
    "Lahore": "Punjab",
    "Rawalpindi": "Punjab",
    "Faisalabad": "Punjab",
    "Karachi": "Sindh",
}

PROPERTY_TYPE_MAP = {
    "house": "house",
    "farm house": "house",
    "flat": "apartment",
    "penthouse": "apartment",
    "upper portion": "apartment",
    "lower portion": "apartment",
    "room": "apartment",
    "plot": "plot",
}


def _to_int(val: str | None) -> int | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        num = int(float(s))
        return num if num >= 0 else None
    except ValueError:
        return None


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def seed_from_csv(csv_path: Path = DEFAULT_CSV_PATH, *, limit: int | None = None, batch_size: int = 5000) -> int:
    """Parse, clean, and bulk-insert house_prices.csv rows into properties."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    session_factory = get_session_factory()
    now = datetime.now(UTC)
    inserted_total = 0

    with session_factory() as db:
        src = db.scalar(select(DataSource).where(DataSource.name == "Pakistan House Prices CSV"))
        if src is None:
            src = DataSource(
                name="Pakistan House Prices CSV",
                source_type="csv",
                license_terms_note="User-provided Pakistan residential property dataset (house_prices.csv).",
                terms_acknowledged=True,
                reliability_score=0.85,
                is_enabled=True,
            )
            db.add(src)
            db.flush()

        existing_count = db.scalar(
            select(func.count(Property.id)).where(Property.source_id == src.id)
        ) or 0
        if existing_count > 0:
            print(f"Database already has {existing_count} rows from '{src.name}'. Skipping duplicate seed.")
            return int(existing_count)

        cities_by_name = {c.name: c for c in db.scalars(select(City)).all()}
        for city_name, province in CITY_PROVINCE_MAP.items():
            if city_name not in cities_by_name:
                city = City(name=city_name, province=province, country="Pakistan", status="active")
                db.add(city)
                db.flush()
                db.add(CitySetting(city_id=city.id, default_commission_pct=1.0, min_comps_for_valuation=5))
                cities_by_name[city_name] = city
        db.commit()

        city_id_map = {name: c.id for name, c in cities_by_name.items()}
        source_id = src.id

    batch: list[dict[str, object]] = []
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            if limit is not None and inserted_total + len(batch) >= limit:
                break

            price_f = _to_float(row.get("price"))
            area_marla = _to_float(row.get("Area_in_Marla"))
            if price_f is None or price_f <= 0 or area_marla is None or area_marla <= 0:
                continue

            price_pkr = int(round(price_f))
            raw_type = (row.get("property_type") or "House").strip()
            ptype = PROPERTY_TYPE_MAP.get(raw_type.lower(), "house")
            raw_purpose = (row.get("purpose") or "For Sale").strip().lower()
            purpose = "rent" if "rent" in raw_purpose else "sale"
            city_name = (row.get("city") or "Lahore").strip()
            location_text = (row.get("location") or city_name).strip()
            bedrooms = _to_int(row.get("bedrooms"))
            baths = _to_int(row.get("baths"))

            area_sqft = round(area_marla * 272.25, 2)
            price_per_sqft = round(price_pkr / max(area_sqft, 1.0), 2)
            title = f"{area_marla:g} Marla {raw_type} in {location_text}, {city_name}"[:300]

            batch.append(
                {
                    "source_id": source_id,
                    "observed_at": now,
                    "city_id": city_id_map.get(city_name),
                    "title": title,
                    "description": f"{raw_type} ({raw_purpose}) in {location_text}, {city_name}.",
                    "category": "residential",
                    "property_type": ptype,
                    "purpose": purpose,
                    "price_pkr": price_pkr,
                    "original_area_value": area_marla,
                    "original_area_unit": "marla",
                    "area_sqft": area_sqft,
                    "price_per_sqft": price_per_sqft,
                    "bedrooms": bedrooms,
                    "bathrooms": baths,
                    "raw_location_text": f"{location_text}, {city_name}"[:255],
                    "location_confidence": 0.85,
                    "geocode_confidence": 0.0,
                    "completeness_score": 0.90,
                    "missing_fields": [],
                    "is_canonical": True,
                    "is_outlier": False,
                    "is_synthetic": False,
                    "status": "available",
                    "last_updated": now,
                    "created_at": now,
                    "updated_at": now,
                }
            )

            if len(batch) >= batch_size:
                with session_factory() as db:
                    db.execute(insert(Property.__table__), batch)
                    db.commit()
                inserted_total += len(batch)
                batch.clear()

    if batch:
        with session_factory() as db:
            db.execute(insert(Property.__table__), batch)
            db.commit()
        inserted_total += len(batch)

    print(f"Seeded {inserted_total} real-estate listings from {csv_path.name}.")
    return inserted_total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed PropAgent DB from house_prices.csv")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    seed_from_csv(args.csv, limit=args.limit)
