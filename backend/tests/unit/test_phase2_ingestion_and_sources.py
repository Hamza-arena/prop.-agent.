"""Phase 2 tests: source authorization, reliability scoring, Listing/PriceHistory ingestion, and RBAC."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, SESSION_COOKIE_NAME, hash_token
from app.core.config import Settings
from app.data_pipeline.pipeline import ingest_listings
from app.data_pipeline.reliability import compute_source_reliability
from app.db.base import Base
from app.db.models.auth import Role, User, UserSession
from app.db.models.canonical import PropertyPriceHistory
from app.db.models.inventory import Listing
from app.db.models.listings import DataSource
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions


def _setup_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed_roles_and_permissions(db)
        for rname in ("data_curator", "model_operator", "admin"):
            if db.scalar(select(Role).where(Role.name == rname)) is None:
                db.add(Role(name=rname, description=rname))
        db.commit()

    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app), factory


def _login_as(client: TestClient, factory: sessionmaker, *, role_name: str, email: str) -> str:  # type: ignore[type-arg]
    raw_tok = secrets.token_urlsafe(32)
    csrf_tok = secrets.token_urlsafe(24)
    with factory() as db:
        role = db.scalar(select(Role).where(Role.name == role_name))
        assert role is not None
        u = User(
            email=email,
            full_name=role_name,
            hashed_password="!",
            role_id=role.id,
            status="active",
            is_active=True,
            preferences={},
        )
        db.add(u)
        db.flush()
        db.add(
            UserSession(
                user_id=u.id,
                session_token_hash=hash_token(raw_tok),
                expires_at=datetime.now(UTC) + timedelta(hours=2),
            )
        )
        db.commit()
    client.cookies.set(SESSION_COOKIE_NAME, raw_tok)
    client.cookies.set(CSRF_COOKIE_NAME, csrf_tok)
    return csrf_tok


def test_source_authorization_rbac_and_ingestion_job_gate() -> None:
    client, factory = _setup_app()

    # data_curator can read but cannot create data sources or trigger ingestion
    curator_csrf = _login_as(client, factory, role_name="data_curator", email="cur@test.pk")
    assert client.get("/api/v1/admin/data-sources").status_code == 200
    assert (
        client.post(
            "/api/v1/admin/data-sources",
            json={
                "name": "Licensed Feed A",
                "source_type": "licensed_api",
                "license_reference": "LIC-2026-01",
                "permitted_use": "Research and valuation",
                "refresh_policy": "daily",
            },
            headers={CSRF_HEADER_NAME: curator_csrf},
        ).status_code
        == 403
    )

    # admin creates data source
    admin_csrf = _login_as(client, factory, role_name="admin", email="adm@test.pk")
    r_src = client.post(
        "/api/v1/admin/data-sources",
        json={
            "name": "Licensed Feed A",
            "source_type": "licensed_api",
            "license_reference": "LIC-2026-01",
            "permitted_use": "Research and valuation",
            "refresh_policy": "daily",
        },
        headers={CSRF_HEADER_NAME: admin_csrf},
    )
    assert r_src.status_code == 201
    src_data = r_src.json()
    assert src_data["reliability_status"] == "unrated"
    src_uuid = src_data["id"]

    # model_operator triggers ingestion job (202)
    op_csrf = _login_as(client, factory, role_name="model_operator", email="op@test.pk")
    r_job = client.post(
        "/api/v1/admin/ingestion/jobs",
        json={"source_ids": [src_uuid], "mode": "incremental", "dry_run": True, "reason": "Initial sync"},
        headers={CSRF_HEADER_NAME: op_csrf},
    )
    assert r_job.status_code == 202
    job_uuid = r_job.json()["id"]
    assert client.get(f"/api/v1/admin/ingestion/jobs/{job_uuid}").status_code == 200

    # admin disables source -> operator trigger rejected with 422
    admin_csrf = _login_as(client, factory, role_name="admin", email="adm2@test.pk")
    assert (
        client.patch(
            f"/api/v1/admin/data-sources/{src_uuid}",
            json={"active": False},
            headers={CSRF_HEADER_NAME: admin_csrf},
        ).status_code
        == 200
    )
    op_csrf = _login_as(client, factory, role_name="model_operator", email="op2@test.pk")
    assert (
        client.post(
            "/api/v1/admin/ingestion/jobs",
            json={"source_ids": [src_uuid], "mode": "incremental", "dry_run": True, "reason": "Blocked sync"},
            headers={CSRF_HEADER_NAME: op_csrf},
        ).status_code
        == 422
    )


def test_ingest_listings_creates_canonical_listing_price_history_and_reliability() -> None:
    _, factory = _setup_app()
    with factory() as db:
        unauth_src = DataSource(
            name="Unauth Source",
            source_type="manual",
            license_terms_note="none",
            terms_acknowledged=False,
            is_enabled=True,
        )
        db.add(unauth_src)
        db.flush()
        with pytest.raises(ValueError):
            ingest_listings(db, [], source=unauth_src)

        auth_src = DataSource(
            name="Authorized Feed",
            source_type="licensed_dataset",
            license_terms_note="Licensed",
            terms_acknowledged=True,
            reliability_score=0.85,
            is_enabled=True,
        )
        db.add(auth_src)
        db.flush()

        job = ingest_listings(
            db,
            [
                {
                    "external_id": "EXT-101",
                    "title": "10 Marla House DHA Phase 6",
                    "property_type": "house",
                    "purpose": "sale",
                    "price": "3.2 crore",
                    "area_value": "10",
                    "area_unit": "marla",
                    "location": "DHA Phase 6 Lahore",
                }
            ],
            source=auth_src,
            is_synthetic=False,
        )
        db.commit()

        assert job.accepted_records == 1
        listing = db.scalar(select(Listing).where(Listing.external_listing_id == "EXT-101"))
        assert listing is not None
        assert listing.asking_price == Decimal("32000000")
        hist = db.scalar(select(PropertyPriceHistory).where(PropertyPriceHistory.listing_id == listing.id))
        assert hist is not None
        assert hist.observed_price == Decimal("32000000")

    now = datetime.now(UTC)
    assert compute_source_reliability(sample_size=0, reliability_score=0.8, last_sync=now) == "unrated"
    assert compute_source_reliability(sample_size=10, reliability_score=0.8, last_sync=now) == "provisional"
    assert compute_source_reliability(sample_size=60, reliability_score=0.85, last_sync=now) == "established"
    assert (
        compute_source_reliability(
            sample_size=60, reliability_score=0.85, last_sync=now - timedelta(days=90), now=now
        )
        == "degraded"
    )
