"""Phase 12 tests: saved searches, watchlists, notifications, versioned reports, and recommendations."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.api.v2.product import _prod_uuid
from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.db.models.system import Notification
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions


def _setup_product_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed_roles_and_permissions(db)
        if db.scalar(select(Role).where(Role.name == "system_service")) is None:
            db.add(Role(name="system_service", description="Internal service identity"))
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


def _login(client: TestClient, *, email: str) -> dict[str, str]:
    pw = "StrongProductPass123!"
    assert (
        client.post(
            "/api/v1/auth/signup",
            json={"email": email, "password": pw, "display_name": "Product User"},
        ).status_code
        == 201
    )
    assert client.post("/api/v1/auth/login", json={"email": email, "password": pw}).status_code == 200
    return {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME) or ""}


def test_saved_searches_watchlists_notifications_reports_and_feed() -> None:
    client, factory = _setup_product_app()
    now = datetime.now(UTC)
    with factory() as db:
        city = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        db.add(city)
        db.flush()
        src = DataSource(
            name="Product Feed",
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
            title="10 Marla House DHA Phase 6",
            description="Corner house",
            property_type="house",
            purpose="sale",
            price_pkr=35_000_000,
            original_area_value=10.0,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=12855.83,
            bedrooms=4,
            bathrooms=5,
            raw_location_text="DHA Phase 6, Lahore",
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add(prop)
        db.commit()
        prop_uuid = str(_prod_uuid("property", prop.id))

    headers = _login(client, email="buyer@example.com")

    # Saved searches CRUD
    ss = client.post(
        "/api/v1/saved-searches",
        json={"name": "DHA Under 4 Cr", "filters": {"purpose": "sale", "price_max_pkr": "40000000"}},
        headers=headers,
    )
    assert ss.status_code == 201, ss.text
    ss_id = ss.json()["id"]
    assert client.get("/api/v1/saved-searches").json()["total"] == 1
    assert client.delete(f"/api/v1/saved-searches/{ss_id}", headers=headers).status_code == 200

    # Watchlists + items
    wl = client.post("/api/v1/watchlists", json={"name": "Top Lahore Picks"}, headers=headers)
    assert wl.status_code == 201, wl.text
    wl_id = wl.json()["id"]
    item = client.post(
        f"/api/v1/watchlists/{wl_id}/items",
        json={"property_id": prop_uuid, "notes": "Visit Sunday"},
        headers=headers,
    )
    assert item.status_code == 201, item.text
    wl_detail = client.get(f"/api/v1/watchlists/{wl_id}")
    assert wl_detail.status_code == 200
    assert wl_detail.json()["item_count"] == 1
    assert client.patch(
        f"/api/v1/watchlists/{wl_id}", json={"name": "Shortlist A"}, headers=headers
    ).json()["name"] == "Shortlist A"

    # Notifications + preferences
    with factory() as db:
        u = db.scalar(select(User).where(User.email == "buyer@example.com"))
        assert u is not None
        db.add(Notification(user_id=u.id, channel="in_app", title="Price Drop", body="Down 5%"))
        db.commit()
    notifs = client.get("/api/v1/notifications").json()
    assert notifs["total"] == 1
    nid = notifs["items"][0]["id"]
    assert client.patch(f"/api/v1/notifications/{nid}", json={"is_read": True}, headers=headers).json()["is_read"] is True
    pref = client.patch(
        "/api/v1/notifications/preferences",
        json={"email_enabled": False, "price_change_alerts": True},
        headers=headers,
    )
    assert pref.status_code == 200
    assert pref.json()["email_enabled"] is False

    # Versioned reports (v1 -> v2)
    rep = client.post(
        "/api/v1/reports",
        json={"property_ids": [prop_uuid], "title": "DHA Investment Memo"},
        headers=headers,
    )
    assert rep.status_code == 201, rep.text
    rep_id = rep.json()["id"]
    assert client.get("/api/v1/reports").json()["total"] == 1

    v2 = client.post(f"/api/v1/reports/{rep_id}/versions", headers=headers)
    assert v2.status_code == 201, v2.text
    assert v2.json()["version"] == 2
    versions = client.get(f"/api/v1/reports/{rep_id}/versions").json()
    assert versions["total"] == 2
    assert [v["version"] for v in versions["items"]] == [1, 2]

    # Personalized feed / recommendations
    rec = client.post(
        "/api/v1/recommendations",
        json={
            "candidate_property_ids": [prop_uuid],
            "criteria": {"purpose": "sale", "budget_max_pkr": "40000000"},
        },
        headers=headers,
    )
    assert rec.status_code == 200, rec.text
    assert len(rec.json()["items"]) == 1
    assert rec.json()["items"][0]["rank"] == 1
