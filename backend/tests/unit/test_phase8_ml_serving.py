"""Phase 8 tests: ML serving p95 <200ms, separate registries, Decimal bounds, drift, public/internal split."""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.api.v2.valuation import _ml_uuid
from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.main import create_app
from app.ml.features import FEATURE_NAMES
from app.ml.serving import SEPARATE_MODEL_REGISTRIES, compute_feature_drift
from app.permissions.registry import seed_roles_and_permissions


def _setup_serving_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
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
        if db.scalar(select(Role).where(Role.name == "model_operator")) is None:
            db.add(Role(name="model_operator", description="Model operator"))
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


def _login_user(client: TestClient, *, email: str) -> dict[str, str]:
    pw = "StrongServingPass123!"
    r_up = client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": pw, "display_name": "Serving User"},
    )
    assert r_up.status_code == 201
    r_in = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r_in.status_code == 200
    return {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME) or ""}


def test_valuation_rent_compare_reproducibility_and_latency() -> None:
    client, factory = _setup_serving_app()
    now = datetime.now(UTC)
    with factory() as db:
        city = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        db.add(city)
        db.flush()
        src = DataSource(
            name="Serving Feed",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()
        p1 = Property(
            source_id=src.id,
            city_id=city.id,
            title="10 Marla House DHA",
            description="House",
            property_type="house",
            purpose="sale",
            price_pkr=35_000_000,
            original_area_value=10.0,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=12855.83,
            bedrooms=4,
            bathrooms=5,
            raw_location_text="DHA Phase 6",
            latitude=31.47,
            longitude=74.45,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        p2 = Property(
            source_id=src.id,
            city_id=city.id,
            title="5 Marla House Johar Town",
            description="House",
            property_type="house",
            purpose="sale",
            price_pkr=18_500_000,
            original_area_value=5.0,
            original_area_unit="marla",
            area_sqft=1125.0,
            price_per_sqft=16444.44,
            bedrooms=3,
            bathrooms=3,
            raw_location_text="Johar Town",
            latitude=31.46,
            longitude=74.27,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add_all([p1, p2])
        db.commit()
        p1_uuid = str(_ml_uuid("property", p1.id))
        p2_uuid = str(_ml_uuid("property", p2.id))

    headers = _login_user(client, email="valuser@example.com")

    # Feature-based sale valuation + reproducibility + p95 < 200ms
    latencies_ms: list[float] = []
    estimates: list[str] = []
    import uuid as _uuid

    city_uuid = str(_uuid.uuid4())
    area_uuid = str(_uuid.uuid4())
    for _ in range(10):
        t0 = time.perf_counter()
        res = client.post(
            "/api/v1/valuation",
            json={
                "city_id": city_uuid,
                "area_id": area_uuid,
                "property_type": "house",
                "area_value": "10",
                "area_unit": "marla",
                "bedrooms": 4,
                "bathrooms": 4,
            },
            headers=headers,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        assert res.status_code == 200, res.text
        data = res.json()
        estimates.append(data["estimated_asking_price_pkr"])
        assert float(data["lower_bound_pkr"]) < float(data["estimated_asking_price_pkr"])
        assert float(data["upper_bound_pkr"]) > float(data["estimated_asking_price_pkr"])

    assert len(set(estimates)) == 1
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1, math.ceil(0.95 * len(latencies_ms)) - 1)]
    assert p95 < 200.0, f"p95 exceeded 200ms: {p95}"

    # Rent estimate uses separate registry
    rent_res = client.post(
        "/api/v1/rent-estimate",
        json={"property_id": p1_uuid},
        headers=headers,
    )
    assert rent_res.status_code == 200, rent_res.text
    assert float(rent_res.json()["estimated_monthly_rent_pkr"]) > 0

    # Compare 2 properties
    cmp_res = client.post(
        "/api/v1/valuation/compare",
        json={"property_ids": [p1_uuid, p2_uuid]},
        headers=headers,
    )
    assert cmp_res.status_code == 200, cmp_res.text
    assert len(cmp_res.json()["items"]) == 2


def test_public_vs_internal_model_versions_and_drift() -> None:
    client, factory = _setup_serving_app()

    # Public versions endpoint needs no auth & never exposes internal keys
    pub = client.get("/api/v1/models/public-versions")
    assert pub.status_code == 200, pub.text
    pub_items = pub.json()["items"]
    names = {item["model_name"] for item in pub_items}
    for req_reg in SEPARATE_MODEL_REGISTRIES:
        assert req_reg in names
    assert "params_json" not in pub.text
    assert "artifact_path" not in pub.text

    # Regular user gets 403 on internal /admin/models/versions
    _login_user(client, email="regular@example.com")
    r_forbidden = client.get("/api/v1/admin/models/versions")
    assert r_forbidden.status_code == 403

    # Elevate user to model_operator -> 200
    with factory() as db:
        u = db.scalar(select(User).where(User.email == "regular@example.com"))
        op_role = db.scalar(select(Role).where(Role.name == "model_operator"))
        assert u is not None and op_role is not None
        u.role_id = op_role.id
        db.commit()

    r_ok = client.get("/api/v1/admin/models/versions")
    assert r_ok.status_code == 200
    assert r_ok.json()["total"] >= 4

    # Drift detection
    baseline_means = {f: 10.0 for f in FEATURE_NAMES}
    baseline_stds = {f: 1.0 for f in FEATURE_NAMES}
    shifted_batch = [[10.0 if i > 0 else 50.0 for i in range(len(FEATURE_NAMES))] for _ in range(5)]
    drift = compute_feature_drift(baseline_means, baseline_stds, shifted_batch)
    assert drift.drift_detected is True
    assert FEATURE_NAMES[0] in drift.drifted_features
