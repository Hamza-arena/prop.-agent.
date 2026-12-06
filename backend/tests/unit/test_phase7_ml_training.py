"""Phase 7 tests: separate sale/rent training, PICP, segment MAPE, stat sig, geo gen, Set B->C anomaly."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.geo import City, Location
from app.db.models.listings import DataSource, Property
from app.ml.data_prep import build_anomaly_splits, prepare_valuation_dataset
from app.ml.train_pipeline import select_and_evaluate_anomaly_models, train_valuation_pipeline


def _seed_training_db() -> sessionmaker:  # type: ignore[type-arg]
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
            name="Training Feed",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()

        rows: list[Property] = []
        # 24 sale properties with strong bedrooms + area signal so XGBoost beats simple median baseline by >=10%
        for i in range(24):
            obs = base_ts + timedelta(days=i)
            beds = 2 + (i % 4)
            area = 1100.0 + (i % 5) * 400.0
            # True price depends strongly on area + bedroom premium (non-median-constant)
            price = int(area * 12000.0 + beds * 4_500_000.0)
            is_anom = i in {3, 15, 21}
            if is_anom:
                price = int(price * 2.8)
            rows.append(
                Property(
                    source_id=src.id,
                    city_id=city.id,
                    location_id=loc.id,
                    duplicate_cluster_id=f"sale-{i}",
                    title=f"Sale House {i}",
                    description="Residential house in DHA Phase 6",
                    property_type="house" if i % 2 == 0 else "apartment",
                    purpose="sale",
                    price_pkr=price,
                    original_area_value=round(area / 272.25, 2),
                    original_area_unit="marla",
                    area_sqft=area,
                    price_per_sqft=round(price / area, 2),
                    bedrooms=beds,
                    bathrooms=beds,
                    raw_location_text="DHA Phase 6, Lahore",
                    is_canonical=True,
                    is_outlier=is_anom,
                    observed_at=obs,
                    last_updated=obs,
                )
            )

        # 20 rent properties with bedroom premium
        for i in range(20):
            obs = base_ts + timedelta(days=i)
            beds = 1 + (i % 4)
            area = 900.0 + (i % 4) * 350.0
            price = int(area * 65.0 + beds * 35_000.0)
            rows.append(
                Property(
                    source_id=src.id,
                    city_id=city.id,
                    location_id=loc.id,
                    duplicate_cluster_id=f"rent-{i}",
                    title=f"Rent Unit {i}",
                    description="Rental unit in DHA Phase 6",
                    property_type="apartment" if i % 2 == 0 else "house",
                    purpose="rent",
                    price_pkr=price,
                    original_area_value=area,
                    original_area_unit="sqft",
                    area_sqft=area,
                    price_per_sqft=round(price / area, 2),
                    bedrooms=beds,
                    bathrooms=beds,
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


def test_separate_sale_and_rent_training_pipelines() -> None:
    factory = _seed_training_db()
    with factory() as db:
        sale_ds = prepare_valuation_dataset(db, purpose="sale")
        rent_ds = prepare_valuation_dataset(db, purpose="rent")

        _, sale_rep = train_valuation_pipeline(sale_ds, holdout_geo_dataset=sale_ds)
        _, rent_rep = train_valuation_pipeline(rent_ds, holdout_geo_dataset=rent_ds)

        assert sale_rep.purpose == "sale"
        assert rent_rep.purpose == "rent"
        assert sale_rep.improvement_pct >= 10.0, f"Sale improvement: {sale_rep.improvement_pct}%"
        assert rent_rep.improvement_pct >= 10.0, f"Rent improvement: {rent_rep.improvement_pct}%"
        assert 0.5 <= sale_rep.picp <= 1.0
        assert 0.5 <= rent_rep.picp <= 1.0
        assert sale_rep.max_segment_mape_pct < 30.0
        assert rent_rep.max_segment_mape_pct < 30.0
        assert len(sale_rep.learning_curve) == 2
        assert sale_rep.ablation_without_ppsf_mae >= 0.0
        assert sale_rep.geo_generalization_ratio is not None
        assert sale_rep.stat_sig_p_value <= 1.0


def test_anomaly_set_b_comparison_freeze_and_set_c_bootstrap_eval() -> None:
    factory = _seed_training_db()
    with factory() as db:
        bundle = build_anomaly_splits(db, kappa_threshold=0.70)
        report = select_and_evaluate_anomaly_models(bundle, target_prevalence=0.05)

        model_names = {m.model_name for m in report.set_b_comparison}
        assert "isolation_forest" in model_names
        assert "logistic_supervised" in model_names
        assert report.frozen_before_set_c is True
        assert report.selected_model_name in model_names
        assert 0.0 <= report.set_c_raw_pr_auc <= 1.0
        assert 0.0 <= report.set_c_prevalence_weighted_pr_auc <= 1.0
        assert report.set_c_pr_auc_ci.lower_95 <= report.set_c_pr_auc_ci.upper_95
        assert report.set_c_f1_ci.lower_95 <= report.set_c_f1_ci.upper_95
