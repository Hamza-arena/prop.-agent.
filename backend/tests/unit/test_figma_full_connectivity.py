"""End-to-end connectivity tests for Figma Discover, AI Search + Map, Property Detail, User & Admin Dashboards."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.flask_app import create_flask_app
from app.ml.serving import seed_default_model_versions
from app.permissions.registry import seed_roles_and_permissions


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m is not None, "CSRF token not found in form"
    return m.group(1)


def test_full_figma_connectivity_and_dashboards(monkeypatch: object) -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    now = datetime.now(UTC)
    with factory() as db:
        seed_roles_and_permissions(db)
        seed_default_model_versions(db)
        cust_role = db.scalar(select(Role).where(Role.name == "customer"))
        adm_role = db.scalar(select(Role).where(Role.name == "super_admin"))
        assert cust_role is not None and adm_role is not None

        db.add_all(
            [
                User(
                    email="buyer@propagent.pk",
                    hashed_password=hash_password("BuyerPropAgent123!"),
                    full_name="Hamza Buyer",
                    role_id=cust_role.id,
                    status="active",
                ),
                User(
                    email="admin@propagent.pk",
                    hashed_password=hash_password("AdminPropAgent123!"),
                    full_name="Admin Lead",
                    role_id=adm_role.id,
                    status="active",
                ),
            ]
        )
        lahore = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        db.add(lahore)
        db.flush()
        src = DataSource(
            name="Zameen Test",
            source_type="licensed_dataset",
            license_terms_note="Test",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()
        prop = Property(
            source_id=src.id,
            city_id=lahore.id,
            title="5 Marla House DHA Phase 6",
            description="Corner house",
            property_type="house",
            purpose="sale",
            price_pkr=26_500_000,
            original_area_value=5.0,
            original_area_unit="marla",
            area_sqft=1361.25,
            price_per_sqft=19467.40,
            bedrooms=3,
            bathrooms=4,
            raw_location_text="DHA Phase 6, Lahore",
            latitude=31.4745,
            longitude=74.4420,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add(prop)
        db.commit()
        prop_ref = f"P-{prop.id}"

    monkeypatch.setattr("app.flask_app.get_session_factory", lambda _url: factory)  # type: ignore[attr-defined]
    app = create_flask_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    client = app.test_client()

    # 1. Discover + images + AI search + Property detail
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert b"/static/img/house-1.svg" in r_home.data
    assert b"DHA Phase 6, Lahore" in r_home.data

    r_ai = client.get("/ai-search")
    assert r_ai.status_code == 200
    assert b"pa-leaflet-map" in r_ai.data

    r_det = client.get(f"/property/{prop_ref}")
    assert r_det.status_code == 200
    assert b"ML VALUATION LAB" in r_det.data
    assert b"Decimal Investment" in r_det.data

    # 2. Interactive AI search, Simulator, and CNIC-masked OCR APIs
    csrf_tok = _extract_csrf(r_home.get_data(as_text=True))
    r_chat = client.post(
        "/api/web/ai-search",
        json={"query": "5 Marla house in DHA Phase 6 under 3 crore"},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert r_chat.status_code == 200
    assert "answer" in r_chat.get_json()

    r_sim = client.post(
        "/api/web/simulate",
        json={"purchase_price_pkr": "26500000", "monthly_rent_pkr": "120000"},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert r_sim.status_code == 200
    assert float(r_sim.get_json()["gross_yield_pct"]) > 0

    r_ocr = client.post(
        "/api/web/ocr-check",
        json={"text": "Owner CNIC 35202-1234567-1", "consent": True},
        headers={"X-CSRFToken": csrf_tok},
    )
    assert r_ocr.status_code == 200
    assert "35202-1234567-1" not in r_ocr.get_json()["redacted_text"]

    # 3. User Dashboard (200) vs Admin Dashboard (403 for customer, 200 for admin)
    login_page = client.get("/login").get_data(as_text=True)
    csrf_login = _extract_csrf(login_page)
    r_login_cust = client.post(
        "/login",
        data={"csrf_token": csrf_login, "email": "buyer@propagent.pk", "password": "BuyerPropAgent123!"},
        follow_redirects=True,
    )
    assert r_login_cust.status_code == 200
    assert client.get("/my-dashboard").status_code == 200
    assert client.get("/admin-console").status_code == 403

    # Log in as admin
    client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/").get_data(as_text=True))})
    csrf_adm = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": csrf_adm, "email": "admin@propagent.pk", "password": "AdminPropAgent123!"},
        follow_redirects=True,
    )
    r_admin = client.get("/admin-console")
    assert r_admin.status_code == 200
    assert b"Model Registry" in r_admin.data
