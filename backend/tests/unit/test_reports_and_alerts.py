"""Tests for Phase 7 HTML/PDF reports, saved-search alerts, and auth/hard-delete."""

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password, verify_password
from app.data_pipeline.pipeline import ingest_listings
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.engagement import Alert, SavedSearch
from app.db.models.listings import DataSource
from app.reports.builder import render_html_report, render_pdf_report


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return factory()


def test_html_and_pdf_reports_contain_limitations_and_evidence() -> None:
    html_out = render_html_report(
        title="DHA Phase 6 Research",
        summary="Estimated value is PKR 5.20 Crore.",
        evidence_ids=["prop:1", "model:xgb-conformal-v1"],
        assumptions=["8% transaction costs"],
        model_versions=["xgb-conformal-v1"],
        trace_id="trace-rep-1",
    )
    assert "Standard Limitations" in html_out
    assert "prop:1" in html_out
    assert "decision-support tool" in html_out.lower()

    pdf_out = render_pdf_report(
        title="DHA Phase 6 Research",
        summary="Estimated value is PKR 5.20 Crore.",
        evidence_ids=["prop:1"],
        assumptions=["8% transaction costs"],
        model_versions=["xgb-conformal-v1"],
        trace_id="trace-rep-1",
    )
    assert pdf_out.startswith(b"%PDF-1.4")
    assert b"Standard Limitations" in pdf_out
    assert b"%%EOF" in pdf_out


def test_saved_search_triggers_alert_on_matching_ingestion() -> None:
    db = _make_session()
    try:
        role = Role(name="user", description="User")
        db.add(role)
        db.flush()
        user = User(
            email="buyer@example.com",
            hashed_password=hash_password("StrongPass123"),
            full_name="Test Buyer",
            role_id=role.id,
            preferences={},
        )
        db.add(user)
        db.flush()

        db.add(
            SavedSearch(
                user_id=user.id,
                name="DHA P6 Houses under 6 Cr",
                filters_json={
                    "canonical_code": "LHR-DHA-P6",
                    "property_type": "house",
                    "purpose": "sale",
                    "max_price_pkr": 60_000_000,
                },
                is_active=True,
            )
        )
        src = DataSource(
            name="Manual Test",
            source_type="manual",
            license_terms_note="Test",
            terms_acknowledged=True,
        )
        db.add(src)
        db.flush()

        ingest_listings(
            db,
            [
                {
                    "title": "10 Marla House DHA Phase 6",
                    "property_type": "house",
                    "purpose": "sale",
                    "price": "5.5 crore",
                    "area_value": 10,
                    "area_unit": "marla",
                    "location": "DHA Phase 6 Lahore",
                }
            ],
            source=src,
            is_synthetic=False,
        )
        db.commit()

        alert_count = db.scalar(select(func.count(Alert.id)))
        assert alert_count == 1
        alert = db.scalar(select(Alert))
        assert alert is not None
        assert "DHA P6 Houses under 6 Cr" in alert.message
    finally:
        db.close()


def test_password_hashing_verification() -> None:
    hashed = hash_password("MySecretPassword99")
    assert verify_password("MySecretPassword99", hashed) == (True, False)
    assert verify_password("WrongPassword", hashed) == (False, False)
