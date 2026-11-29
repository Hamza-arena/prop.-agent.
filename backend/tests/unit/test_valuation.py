"""Unit and integration tests for Phase 3 valuation ML pipeline and ValuationAgent."""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.agents.valuation import ValuationAgent
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.listings import Property
from app.ml.training import build_training_rows, time_and_leakage_safe_split, train_valuation_models
from app.schemas.valuation import ValuationRequest


def _make_seeded_session(count: int = 800) -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = factory()
    seed_database(db, count=count, seed=42)
    return db


def test_leakage_safe_split_prevents_duplicate_cluster_overlap() -> None:
    db = _make_seeded_session(800)
    try:
        rows, _, _, _ = build_training_rows(db)
        train_rows, cal_rows, test_rows = time_and_leakage_safe_split(rows)
        train_clusters = {r.duplicate_cluster_id for r in train_rows if r.duplicate_cluster_id}
        cal_clusters = {r.duplicate_cluster_id for r in cal_rows if r.duplicate_cluster_id}
        test_clusters = {r.duplicate_cluster_id for r in test_rows if r.duplicate_cluster_id}

        assert len(train_clusters & test_clusters) == 0
        assert len(train_clusters & cal_clusters) == 0
        assert len(cal_clusters & test_clusters) == 0
    finally:
        db.close()


def test_train_valuation_models_and_conformal_coverage() -> None:
    db = _make_seeded_session(800)
    try:
        bundle = train_valuation_models(db, save_artifact=False)
        metrics = bundle.metrics
        assert "xgboost" in metrics
        assert "baseline_median_ppsf" in metrics
        assert "baseline_linear_regression" in metrics
        assert metrics["conformal_empirical_coverage"] >= 0.65
        assert metrics["xgboost"]["mae_pkr"] > 0
    finally:
        db.close()


def test_valuation_agent_returns_interval_comparables_and_formula() -> None:
    db = _make_seeded_session(800)
    try:
        bundle = train_valuation_models(db, save_artifact=False)
        prop = db.scalar(
            select(Property).where(Property.purpose == "sale", Property.is_canonical.is_(True))
        )
        assert prop is not None

        res = ValuationAgent().run(
            db,
            request=ValuationRequest(property_id=prop.id),
            bundle=bundle,
            trace_id="t-val-1",
        )
        assert res.status == "ok"
        assert res.result is not None
        out = res.result
        assert out.low_pkr <= out.estimate_pkr <= out.high_pkr
        assert out.comparables_count >= 1
        assert len(res.evidence_ids) >= 2
        assert out.asking_vs_estimate_pct is not None
        expected_pct = round(((prop.price_pkr - out.estimate_pkr) / out.estimate_pkr) * 100.0, 2)
        assert out.asking_vs_estimate_pct == expected_pct

        # Unknown / sparse area triggers low-coverage warning
        sparse_res = ValuationAgent().run(
            db,
            request=ValuationRequest(
                canonical_code="LHR-UNKNOWN-AREA",
                property_type="house",
                area_sqft=2722.5,
            ),
            bundle=bundle,
            trace_id="t-val-2",
        )
        assert sparse_res.result is not None
        assert sparse_res.result.coverage_level == "low"
        assert sparse_res.confidence == "low"
    finally:
        db.close()
