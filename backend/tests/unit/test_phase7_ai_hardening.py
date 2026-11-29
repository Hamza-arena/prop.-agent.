"""Tests for Phase 7 AI hardening: model artifact SHA-256 verification and embedding backfill."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.engagement import ModelRegistry
from app.db.models.listings import PropertyEmbedding
from app.ml.inference import load_or_train_bundle
from app.ml.training import train_valuation_models
from app.retrieval.hybrid import backfill_property_embeddings


def test_model_sha256_tamper_detection_and_embedding_backfill() -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with factory() as db:
        seed_database(db, count=200, seed=7)
        db.commit()

        # Embedding backfill populates missing rows
        created = backfill_property_embeddings(db, limit=100)
        db.commit()
        assert created >= 40
        assert len(db.scalars(select(PropertyEmbedding)).all()) >= 40

        # Train and verify SHA-256 is stored and load succeeds
        bundle = train_valuation_models(db, version="test-sha-v1", save_artifact=True)
        db.commit()
        assert bundle.metrics.get("artifact_sha256")
        loaded = load_or_train_bundle(db)
        assert loaded.version == "test-sha-v1"

        # Tamper with artifact file -> load_or_train_bundle must refuse to unpickle
        promoted = db.scalar(
            select(ModelRegistry)
            .where(ModelRegistry.version == "test-sha-v1")
            .order_by(ModelRegistry.id.desc())
        )
        assert promoted is not None
        artifact = Path(promoted.artifact_path)
        orig_bytes = artifact.read_bytes()
        try:
            artifact.write_bytes(orig_bytes + b"tamper")
            with pytest.raises(ValueError, match="SHA-256 mismatch"):
                load_or_train_bundle(db)
        finally:
            artifact.unlink(missing_ok=True)
