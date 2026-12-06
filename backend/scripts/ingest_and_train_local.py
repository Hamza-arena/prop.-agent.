"""Ingest user-provided Zameen CSV into local DB and train/register sale & rent ML models."""

from __future__ import annotations

import csv
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.data_pipeline.normalizers import normalize_area_sqft
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.db.session import get_engine, get_session_factory
from app.ml.data_prep import prepare_valuation_dataset
from app.ml.serving import register_model_version, seed_default_model_versions
from app.ml.train_pipeline import train_valuation_pipeline
from app.permissions.registry import seed_roles_and_permissions

_AREA_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(Marla|Kanal)", re.IGNORECASE)


def main(max_rows: int = 400) -> None:
    cfg = get_settings()
    engine = get_engine(cfg.database_url)
    Base.metadata.create_all(engine)
    factory = get_session_factory(cfg.database_url)

    csv_path = Path(__file__).resolve().parents[2] / "zameen-property-data.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV dataset not found: {csv_path}")

    with factory() as db:
        seed_roles_and_permissions(db)
        seed_default_model_versions(db)

        # Ensure demo user & admin for local testing
        admin_role = db.scalar(select(Role).where(Role.name == "super_admin"))
        cust_role = db.scalar(select(Role).where(Role.name == "customer"))
        if admin_role and db.scalar(select(User).where(User.email == "admin@propagent.pk")) is None:
            db.add(
                User(
                    email="admin@propagent.pk",
                    hashed_password=hash_password("AdminPropAgent123!"),
                    full_name="PropAgent Admin",
                    role_id=admin_role.id,
                    status="active",
                )
            )
        if cust_role and db.scalar(select(User).where(User.email == "buyer@propagent.pk")) is None:
            db.add(
                User(
                    email="buyer@propagent.pk",
                    hashed_password=hash_password("BuyerPropAgent123!"),
                    full_name="Hamza Investor",
                    role_id=cust_role.id,
                    status="active",
                )
            )

        src = db.scalar(select(DataSource).where(DataSource.name == "Zameen User CSV"))
        if src is None:
            src = DataSource(
                name="Zameen User CSV",
                source_type="licensed_dataset",
                license_terms_note="User-provided dataset for local ML training & evaluation.",
                terms_acknowledged=True,
                is_enabled=True,
            )
            db.add(src)
            db.flush()

        existing_count = len(db.scalars(select(Property.id).limit(50)).all())
        if existing_count < 40:
            cities_cache: dict[str, City] = {
                c.name: c for c in db.scalars(select(City)).all()
            }
            now = datetime.now(UTC)
            added = 0
            sale_added = 0
            rent_added = 0
            with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                for idx, row in enumerate(reader):
                    if added >= max_rows:
                        break
                    city_name = (row.get("city") or "").strip()
                    if city_name not in {"Lahore", "Islamabad", "Karachi"}:
                        continue
                    raw_purpose = (row.get("purpose") or "").strip().lower()
                    purpose = "rent" if "rent" in raw_purpose else "sale"
                    if purpose == "sale" and sale_added >= max_rows // 2:
                        continue
                    if purpose == "rent" and rent_added >= max_rows // 2:
                        continue

                    m_area = _AREA_RE.search(row.get("area") or "")
                    if not m_area:
                        continue
                    area_val = float(m_area.group(1))
                    area_unit = m_area.group(2).lower()
                    area_sqft, _, _ = normalize_area_sqft(area_val, area_unit)
                    if area_sqft <= 0:
                        continue

                    try:
                        price = int(float(row.get("price") or 0))
                        lat = float(row.get("latitude") or 31.4697)
                        lng = float(row.get("longitude") or 74.3461)
                        beds = int(float(row.get("bedrooms") or 3))
                        baths = int(float(row.get("baths") or 3))
                    except ValueError:
                        continue
                    if price <= 0:
                        continue

                    ptype_raw = (row.get("property_type") or "house").strip().lower()
                    ptype = "apartment" if "flat" in ptype_raw else ("plot" if "plot" in ptype_raw else "house")

                    city_obj = cities_cache.get(city_name)
                    if city_obj is None:
                        city_obj = City(
                            name=city_name,
                            province=(row.get("province_name") or "Punjab").strip(),
                            country="Pakistan",
                            status="active",
                        )
                        db.add(city_obj)
                        db.flush()
                        cities_cache[city_name] = city_obj

                    loc_name = (row.get("location") or "Central").strip()
                    obs = now - timedelta(days=max(0, 120 - (idx % 120)))
                    db.add(
                        Property(
                            source_id=src.id,
                            city_id=city_obj.id,
                            duplicate_cluster_id=f"csv-{row.get('property_id', idx)}",
                            title=f"{area_val:g} {area_unit.title()} {ptype.title()} in {loc_name}, {city_name}",
                            description=f"Verified CSV listing in {loc_name}, {city_name}.",
                            property_type=ptype,
                            purpose=purpose,
                            price_pkr=price,
                            original_area_value=area_val,
                            original_area_unit=area_unit,
                            area_sqft=area_sqft,
                            price_per_sqft=round(price / area_sqft, 2),
                            bedrooms=beds,
                            bathrooms=baths,
                            raw_location_text=f"{loc_name}, {city_name}",
                            latitude=lat,
                            longitude=lng,
                            is_canonical=True,
                            is_outlier=False,
                            observed_at=obs,
                            last_updated=obs,
                        )
                    )
                    added += 1
                    if purpose == "sale":
                        sale_added += 1
                    else:
                        rent_added += 1
            db.flush()
            print(f"Ingested {added} CSV listings (sale={sale_added}, rent={rent_added}).")

        # Train & register real sale & rent models on the ingested dataset
        for purp in ("sale", "rent"):
            ds = prepare_valuation_dataset(db, purpose=purp)
            if ds.train:
                _, rep = train_valuation_pipeline(ds)
                register_model_version(
                    db,
                    model_name=f"valuation_{purp}",
                    version="v1.1.0-csv",
                    data_hash=ds.manifest_sha256,
                    params_json={"n_estimators": 60, "max_depth": 3, "train_rows": len(ds.train)},
                    metrics_json={
                        "mae_pkr": rep.model_mae_pkr,
                        "baseline_mae_pkr": rep.baseline_mae_pkr,
                        "improvement_pct": rep.improvement_pct,
                        "picp": rep.picp,
                    },
                    artifact_path=f"artifacts/valuation_{purp}/v1.1.0-csv.bin",
                    status="active",
                    public_safe_metadata={
                        "evaluation_summary": (
                            f"Trained on {len(ds.train)} {purp} CSV listings; "
                            f"PICP={rep.picp:.2f}, improvement={rep.improvement_pct:.1f}%."
                        ),
                        "limitations": [
                            "Asking-price estimate based on historical listing data.",
                            "Not a certified bank appraisal.",
                        ],
                    },
                )
                print(
                    f"Trained valuation_{purp}: MAE={rep.model_mae_pkr:,.0f} PKR, "
                    f"improvement={rep.improvement_pct:.1f}%, PICP={rep.picp:.2f}"
                )
        db.commit()


if __name__ == "__main__":
    main()
