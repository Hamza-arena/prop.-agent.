"""Integration tests for ingestion pipeline, dedup, outliers, coverage, and synthetic seed."""

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.data_pipeline.coverage import compute_coverage_report
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.engagement import ReviewQueue
from app.db.models.listings import Property


def _make_sqlite_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return factory()


def test_seed_produces_thousands_of_normalized_records_with_clusters_and_coverage() -> None:
    db = _make_sqlite_session()
    try:
        summary = seed_database(db, count=2000, seed=42)
        assert summary["accepted"] >= 2000
        assert summary["rejected"] == 0

        total_props = db.scalar(select(func.count(Property.id)))
        assert total_props is not None and total_props >= 2000

        synthetic_count = db.scalar(
            select(func.count(Property.id)).where(Property.is_synthetic.is_(True))
        )
        assert synthetic_count == total_props

        # Duplicate clusters detected
        dup_clusters = db.scalar(
            select(func.count(func.distinct(Property.duplicate_cluster_id))).where(
                Property.duplicate_cluster_id.is_not(None)
            )
        )
        assert dup_clusters is not None and dup_clusters >= 10

        # Outliers flagged and queued
        outlier_count = db.scalar(
            select(func.count(Property.id)).where(Property.is_outlier.is_(True))
        )
        assert outlier_count is not None and outlier_count >= 5

        queued = db.scalar(select(func.count(ReviewQueue.id)))
        assert queued is not None and queued >= 5

        # Coverage report covers multiple Lahore areas
        cov = compute_coverage_report(db, stale_days=30)
        assert cov["has_synthetic_data"] is True
        assert cov["total_properties"] >= 2000
        assert len(cov["areas"]) >= 10
    finally:
        db.close()
