"""Phase 9 tests: Decimal investment engine, H-06 validators, H-04 server-derived constraints, G-14 yield gate."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.api.v2.investment import _inv_uuid
from app.contracts.requests import InvestmentAssumptions
from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import AuditLog, Role
from app.db.models.geo import City
from app.db.models.listings import DataSource, Property
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions
from app.services.investment_decimal import calculate_investment_decimal


def _setup_inv_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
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
    pw = "StrongInvestPass123!"
    assert (
        client.post(
            "/api/v1/auth/signup",
            json={"email": email, "password": pw, "display_name": "Investor"},
        ).status_code
        == 201
    )
    assert client.post("/api/v1/auth/login", json={"email": email, "password": pw}).status_code == 200
    return {CSRF_HEADER_NAME: client.cookies.get(CSRF_COOKIE_NAME) or ""}


def test_decimal_engine_validators_and_server_derived_constraints() -> None:
    assump = InvestmentAssumptions(
        purchase_price_pkr=Decimal("30000000"),
        monthly_rent_pkr=Decimal("150000"),
        transaction_cost_pct=Decimal("8.0"),
        annual_maintenance_pkr=Decimal("120000"),
        annual_property_tax_pkr=Decimal("30000"),
        vacancy_rate_pct=Decimal("8.33"),
        use_financing=False,
    )
    res = calculate_investment_decimal(assump, monthly_rent_pkr=Decimal("150000"), holding_years=5)
    assert isinstance(res.total_investment_pkr, Decimal)
    assert isinstance(res.gross_yield_pct, Decimal)
    assert isinstance(res.net_yield_pct, Decimal)
    assert res.transaction_costs_pkr == Decimal("2400000")
    assert res.total_investment_pkr == Decimal("32400000")
    assert res.all_constraints_met is True

    # Holding-period validator
    with pytest.raises(ValueError):
        calculate_investment_decimal(assump, monthly_rent_pkr=Decimal("150000"), holding_years=40)


def test_yield_comparability_gate_and_investment_scenarios() -> None:
    client, factory = _setup_inv_app()
    now = datetime.now(UTC)
    with factory() as db:
        lahore = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        karachi = City(name="Karachi", province="Sindh", country="Pakistan", status="active")
        db.add_all([lahore, karachi])
        db.flush()
        src = DataSource(
            name="Inv Feed",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()

        sale_house = Property(
            source_id=src.id,
            city_id=lahore.id,
            title="10 Marla House Lahore",
            description="Sale house",
            property_type="house",
            purpose="sale",
            price_pkr=35_000_000,
            original_area_value=10.0,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=12855.83,
            bedrooms=4,
            bathrooms=4,
            raw_location_text="DHA Phase 6",
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        # Only a Karachi apartment rental exists -> G-14 mismatch!
        mismatched_rent = Property(
            source_id=src.id,
            city_id=karachi.id,
            title="2 Bed Apt Karachi",
            description="Rent apt",
            property_type="apartment",
            purpose="rent",
            price_pkr=120_000,
            original_area_value=1200.0,
            original_area_unit="sqft",
            area_sqft=1200.0,
            price_per_sqft=100.0,
            bedrooms=2,
            bathrooms=2,
            raw_location_text="Clifton",
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add_all([sale_house, mismatched_rent])
        db.commit()
        sale_uuid = str(_inv_uuid("property", sale_house.id))

    headers = _login(client, email="invuser@example.com")

    # G-14 blocks mismatched yield pair without override
    r_block = client.post(
        "/api/v1/yield/predict",
        json={"property_id": sale_uuid, "monthly_rent_pkr": "140000"},
        headers=headers,
    )
    assert r_block.status_code == 422, r_block.text

    # G-14 allows with authenticated server-audited override
    r_override = client.post(
        "/api/v1/yield/predict",
        params={"override_confirmed": True, "override_reason": "Owner-provided lease quote"},
        json={"property_id": sale_uuid, "monthly_rent_pkr": "140000"},
        headers=headers,
    )
    assert r_override.status_code == 200, r_override.text
    with factory() as db:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "yield_comparability_override"))
        assert audit is not None

    # Calculate + H-06 invalid transaction_cost_pct rejected
    r_bad = client.post(
        "/api/v1/investment/calculate",
        json={"purchase_price_pkr": "30000000", "transaction_cost_pct": "75"},
        headers=headers,
    )
    assert r_bad.status_code == 422

    r_calc = client.post(
        "/api/v1/investment/calculate",
        json={
            "property_id": sale_uuid,
            "purchase_price_pkr": "35000000",
            "monthly_rent_pkr": "175000",
            "transaction_cost_pct": "8.0",
        },
        headers=headers,
    )
    assert r_calc.status_code == 200, r_calc.text
    assert r_calc.json()["assumptions"]["all_constraints_met"] is True

    # Create 2 scenarios, list, and compare
    s1 = client.post(
        "/api/v1/investment/scenarios",
        json={
            "property_id": sale_uuid,
            "scenario_name": "Cash Scenario",
            "assumptions": {
                "purchase_price_pkr": "35000000",
                "monthly_rent_pkr": "175000",
                "use_financing": False,
            },
        },
        headers=headers,
    )
    assert s1.status_code == 201, s1.text
    s2 = client.post(
        "/api/v1/investment/scenarios",
        json={
            "property_id": sale_uuid,
            "scenario_name": "Financed Scenario",
            "assumptions": {
                "purchase_price_pkr": "35000000",
                "monthly_rent_pkr": "175000",
                "use_financing": True,
                "down_payment_pct": "30",
            },
        },
        headers=headers,
    )
    assert s2.status_code == 201

    listed = client.get("/api/v1/investment/scenarios")
    assert listed.status_code == 200
    assert listed.json()["total"] == 2

    cmp_res = client.post(
        "/api/v1/investment/scenarios/compare",
        params={"scenario_ids": [s1.json()["id"], s2.json()["id"]]},
        headers=headers,
    )
    assert cmp_res.status_code == 200, cmp_res.text
    assert len(cmp_res.json()["scenarios"]) == 2
