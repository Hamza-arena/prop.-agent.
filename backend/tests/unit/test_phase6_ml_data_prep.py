"""Phase 6 tests: separate sale/rent datasets, leakage audit, baselines, Anomaly Set A/B/C, T-ANOM-PRICE."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.geo import City, Location
from app.db.models.listings import DataSource, Property
from app.ml.data_prep import (
    build_anomaly_splits,
    cohens_kappa,
    map_anom_price_binary,
    prepare_valuation_dataset,
)


def _seed_ml_db() -> sessionmaker:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    base_ts = datetime(2025, 1, 1, tzinfo=UTC)
    with factory() as db:
        city = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        db.add(city)
        db.flush()
        loc = Location(
            canonical_code="LHR-DHA-P6",
            city="Lahore",
            society="DHA",
            phase="Phase 6",
            level="phase",
            marla_sqft=272.25,
        )
        db.add(loc)
        src = DataSource(
            name="ML Feed",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()

        rows: list[Property] = []
        # 12 sale properties (including a shared duplicate cluster)
        for i in range(12):
            obs = base_ts + timedelta(days=i)
            cluster = "dup-cluster-1" if i in {0, 1} else f"uniq-sale-{i}"
            area = 1361.25 if i % 2 == 0 else 2722.5
            price = int(area * (14000 + (i * 250)))
            rows.append(
                Property(
                    source_id=src.id,
                    city_id=city.id,
                    location_id=loc.id,
                    duplicate_cluster_id=cluster,
                    title=f"Sale House {i}",
                    description="Residential house in DHA Phase 6",
                    property_type="house",
                    purpose="sale",
                    price_pkr=price,
                    original_area_value=5.0 if i % 2 == 0 else 10.0,
                    original_area_unit="marla",
                    area_sqft=area,
                    price_per_sqft=round(price / area, 2),
                    bedrooms=4,
                    bathrooms=4,
                    raw_location_text="DHA Phase 6, Lahore",
                    is_canonical=(i != 1),
                    is_outlier=(i == 11),
                    observed_at=obs,
                    last_updated=obs,
                )
            )

        # 10 rent properties
        for i in range(10):
            obs = base_ts + timedelta(days=i)
            area = 1200.0
            price = 110_000 + (i * 5000)
            rows.append(
                Property(
                    source_id=src.id,
                    city_id=city.id,
                    location_id=loc.id,
                    duplicate_cluster_id=f"uniq-rent-{i}",
                    title=f"Rent Apt {i}",
                    description="Apartment for rent in DHA Phase 6",
                    property_type="apartment",
                    purpose="rent",
                    price_pkr=price,
                    original_area_value=1200.0,
                    original_area_unit="sqft",
                    area_sqft=area,
                    price_per_sqft=round(price / area, 2),
                    bedrooms=2,
                    bathrooms=2,
                    raw_location_text="DHA Phase 6, Lahore",
                    is_canonical=True,
                    is_outlier=False,
                    observed_at=obs,
                    last_updated=obs,
                )
            )
        db.add_all(rows)
        db.commit()
    return factory


def test_separate_sale_and_rent_datasets_leakage_and_baselines() -> None:
    factory = _seed_ml_db()
    with factory() as db:
        sale_ds = prepare_valuation_dataset(db, purpose="sale")
        rent_ds = prepare_valuation_dataset(db, purpose="rent")

        assert sale_ds.purpose == "sale"
        assert rent_ds.purpose == "rent"
        # Non-outlier sale count = 11; rent count = 10
        assert len(sale_ds.train) + len(sale_ds.val) + len(sale_ds.test) == 11
        assert len(rent_ds.train) + len(rent_ds.val) + len(rent_ds.test) == 10

        assert sale_ds.leakage_audit.passed is True
        assert sale_ds.leakage_audit.id_overlap_count == 0
        assert sale_ds.leakage_audit.cluster_overlap_count == 0
        assert sale_ds.leakage_audit.temporal_order_ok is True

        assert rent_ds.leakage_audit.passed is True
        assert sale_ds.val_baseline_metrics.mae_pkr > 0
        assert rent_ds.val_baseline_metrics.mae_pkr > 0
        assert len(sale_ds.manifest_sha256) == 64
        assert sale_ds.manifest_sha256 != rent_ds.manifest_sha256


def test_anomaly_sets_abc_binary_mapping_kappa_and_set_c_lock() -> None:
    assert map_anom_price_binary("severe") == 1
    assert map_anom_price_binary("anomalous") == 1
    assert map_anom_price_binary("minor") == 0
    assert map_anom_price_binary("normal") == 0
    with pytest.raises(ValueError):
        map_anom_price_binary("unknown_tier")

    kappa_high = cohens_kappa([1, 0, 1, 0, 1, 0, 0, 0], [1, 0, 1, 0, 1, 0, 0, 0])
    assert kappa_high == 1.0

    factory = _seed_ml_db()
    with factory() as db:
        bundle = build_anomaly_splits(
            db,
            rater_a_labels=[1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
            rater_b_labels=[1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
            kappa_threshold=0.70,
        )
        assert len(bundle.set_a) > 0
        assert len(bundle.set_b) > 0
        assert len(bundle.set_c) > 0
        assert bundle.binary_mapping_applied_before_lock is True
        assert bundle.set_c_locked is True
        assert bundle.kappa_threshold_met is True
        assert bundle.leakage_audit.passed is True
        assert len(bundle.manifest_sha256) == 64
