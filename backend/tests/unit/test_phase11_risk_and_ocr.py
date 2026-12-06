"""Phase 11 tests: Risk T-ANOM-PRICE/DUP, OCR CNIC masking, consent, curator scope, two-phase deletion."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.api.v2.risk import _risk_uuid
from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import AuditLog, ConsentRecord, Role, User
from app.db.models.canonical import DocumentAccessLog
from app.db.models.engagement import ReviewQueue
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions


def _setup_risk_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed_roles_and_permissions(db)
        for role_name in ("system_service", "data_curator"):
            if db.scalar(select(Role).where(Role.name == role_name)) is None:
                db.add(Role(name=role_name, description=f"{role_name} role"))
        db.commit()

    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            field_encryption_key="test-field-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app), factory


def _signup_login(client: TestClient, *, email: str) -> dict[str, str]:
    pw = "StrongRiskPass123!"
    assert (
        client.post(
            "/api/v1/auth/signup",
            json={"email": email, "password": pw, "display_name": "Risk User"},
        ).status_code
        == 201
    )
    assert client.post("/api/v1/auth/login", json={"email": email, "password": pw}).status_code == 200
    return {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME) or ""}


def test_ocr_privacy_cnic_masking_consent_curator_scope_and_deletion() -> None:
    client, factory = _setup_risk_app()
    owner_headers = _signup_login(client, email="docowner@example.com")

    # 100% consent capture on upload-init
    init_res = client.post(
        "/api/v1/documents/upload-init",
        json={
            "file_name": "fard_35202-1234567-1.pdf",
            "content_type": "application/pdf",
            "size_bytes": 102400,
            "purpose": "property_information_review",
            "consent": True,
            "consent_notice_version": "v2.4.3",
        },
        headers=owner_headers,
    )
    assert init_res.status_code == 201, init_res.text
    doc_id = init_res.json()["document_id"]

    with factory() as db:
        consent = db.scalar(select(ConsentRecord))
        assert consent is not None and consent.granted is True

    # Analyze document with CNIC -> 100% masked + creates low-confidence ReviewQueue item
    an_res = client.post(
        f"/api/v1/documents/{doc_id}/analyze",
        json={"document_id": doc_id},
        headers=owner_headers,
    )
    assert an_res.status_code == 200, an_res.text
    assert an_res.json()["status"] == "complete"

    # Owner review view -> 100% CNIC masked, never says "Verified" or "Safe"
    rev_res = client.get(f"/api/v1/documents/{doc_id}/review")
    assert rev_res.status_code == 200, rev_res.text
    rev_data = rev_res.json()
    assert "35202-1234567-1" not in rev_res.text
    assert "Verified" not in rev_res.text
    assert len(rev_data["fields"]) >= 2

    # Field correction
    corr_res = client.post(
        f"/api/v1/documents/{doc_id}/fields/extracted_summary/correction",
        json={"corrected_value": "Plot 10 Marla CNIC 35202-7654321-9", "reason": "Clarify plot size"},
        headers=owner_headers,
    )
    assert corr_res.status_code == 200
    assert "35202-7654321-9" not in corr_res.json()["corrected_value"]

    # Curator limited-access flow: unassigned curator gets 403 + AuditLog
    curator_headers = _signup_login(client, email="curator@example.com")
    with factory() as db:
        curator = db.scalar(select(User).where(User.email == "curator@example.com"))
        cur_role = db.scalar(select(Role).where(Role.name == "data_curator"))
        assert curator is not None and cur_role is not None
        curator.role_id = cur_role.id
        curator_id = curator.id
        db.commit()

    r_denied = client.get(f"/api/v1/documents/{doc_id}/review")
    assert r_denied.status_code == 403
    with factory() as db:
        denied_audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "document_access_denied")
        )
        assert denied_audit is not None

    # Assign ReviewQueue item to curator -> curator can now review & resolve
    with factory() as db:
        rq = db.scalar(select(ReviewQueue))
        assert rq is not None
        rq.payload_json = {**(rq.payload_json or {}), "assigned_to_user_id": curator_id}
        db.commit()
        rq_uuid = str(_risk_uuid("review_item", rq.id))

    r_allowed = client.get(f"/api/v1/documents/{doc_id}/review")
    assert r_allowed.status_code == 200
    rq_list = client.get("/api/v1/review-queue")
    assert rq_list.status_code == 200
    assert rq_list.json()["total"] == 1
    rq_res = client.post(
        f"/api/v1/review-queue/{rq_uuid}/resolve",
        json={"disposition": "resolved", "resolution_note": "OCR field confirmed"},
        headers=curator_headers,
    )
    assert rq_res.status_code == 200

    # Two-phase deletion status as owner
    _signup_login(client, email="other_owner@example.com")
    # Re-login as original owner
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "docowner@example.com", "password": "StrongRiskPass123!"},
        ).status_code
        == 200
    )
    owner_headers = {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME) or ""}

    del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=owner_headers)
    assert del_res.status_code == 200, del_res.text
    job_id = del_res.json()["job_id"]
    assert del_res.json()["status"] == "running"
    assert del_res.json()["backup_purge_status"] == "pending"

    done_res = client.get(f"/api/v1/deletions/{job_id}", params={"complete_backup_purge": True})
    assert done_res.status_code == 200
    assert done_res.json()["status"] == "completed"
    assert done_res.json()["backup_purge_status"] == "complete"

    with factory() as db:
        logs = list(db.scalars(select(DocumentAccessLog)).all())
        assert len(logs) >= 4


def test_risk_anomaly_scoring_uses_needs_review_never_fraud() -> None:
    client, factory = _setup_risk_app()
    now = datetime.now(UTC)
    with factory() as db:
        city = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        db.add(city)
        db.flush()
        src = DataSource(
            name="Risk Feed",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()
        prop = Property(
            source_id=src.id,
            city_id=city.id,
            duplicate_cluster_id="dup-1",
            title="Suspicious Outlier Listing",
            description="Outlier",
            property_type="house",
            purpose="sale",
            price_pkr=150_000_000,
            original_area_value=5.0,
            original_area_unit="marla",
            area_sqft=1361.25,
            price_per_sqft=110192.84,
            raw_location_text="DHA Phase 6",
            is_canonical=False,
            is_outlier=True,
            status="available",
            last_updated=now,
        )
        db.add(prop)
        db.commit()
        prop_uuid = str(_risk_uuid("property", prop.id))

    headers = _signup_login(client, email="riskscorer@example.com")
    res = client.post(f"/api/v1/risk/property/{prop_uuid}", headers=headers)
    assert res.status_code == 200, res.text
    findings = res.json()["findings"]
    assert len(findings) == 2
    types = {f["finding_type"] for f in findings}
    assert types == {"T-ANOM-PRICE", "T-ANOM-DUP"}
    assert all(f["status"] == "needs_review" for f in findings)
    assert "fraud" not in res.text.lower().replace("never fraud", "")
