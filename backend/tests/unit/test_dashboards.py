"""Tests for Phase 6 server-aggregated dashboards, 12 charts, role scoping, and CSV export."""

from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.listings import DataSource, Property
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions
from app.services.dashboards import build_dashboard_payload
from app.services.sales import accept_offer_and_create_sale, record_payment, submit_offer


def test_dashboard_aggregates_role_scoping_and_csv_export() -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        admin = User(
            email="admin@dash.test",
            full_name="Admin",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["super_admin"].id,
            is_active=True,
            status="active",
        )
        agent1 = User(
            email="agent1@dash.test",
            full_name="Agent One",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["sales_agent"].id,
            is_active=True,
            status="active",
        )
        agent2 = User(
            email="agent2@dash.test",
            full_name="Agent Two",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["sales_agent"].id,
            is_active=True,
            status="active",
        )
        buyer = User(
            email="buyer@dash.test",
            full_name="Buyer",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["customer"].id,
            is_active=True,
            status="active",
        )
        db.add_all([admin, agent1, agent2, buyer])
        db.flush()

        ds = DataSource(name="manual", source_type="manual", license_terms_note="Internal")
        db.add(ds)
        db.flush()

        p1 = Property(
            source_id=ds.id,
            title="House 1",
            property_type="house",
            purpose="sale",
            price_pkr=30_000_000,
            original_area_value=10,
            original_area_unit="marla",
            area_sqft=2250.0,
            price_per_sqft=13333.33,
            raw_location_text="DHA",
            status="available",
            listed_by_user_id=agent1.id,
        )
        p2 = Property(
            source_id=ds.id,
            title="Plot 2",
            property_type="plot",
            purpose="sale",
            price_pkr=20_000_000,
            original_area_value=10,
            original_area_unit="marla",
            area_sqft=2250.0,
            price_per_sqft=8888.89,
            raw_location_text="Bahria",
            status="available",
            listed_by_user_id=agent2.id,
        )
        db.add_all([p1, p2])
        db.flush()

        o1 = submit_offer(db, prop=p1, actor=buyer, offer_amount_pkr=Decimal("30000000"), agent_id=agent1.id)
        s1 = accept_offer_and_create_sale(db, offer=o1, actor=agent1, down_payment_pkr=Decimal("10000000"))
        record_payment(db, sale=s1, actor=agent1, amount_pkr=Decimal("10000000"))

        o2 = submit_offer(db, prop=p2, actor=buyer, offer_amount_pkr=Decimal("20000000"), agent_id=agent2.id)
        accept_offer_and_create_sale(db, offer=o2, actor=agent2, down_payment_pkr=Decimal("5000000"))
        db.commit()

        admin_dash = build_dashboard_payload(db, user=admin)
        assert admin_dash["scope"] == "organization"
        assert admin_dash["kpis"]["active_sales"] == 2
        assert admin_dash["kpis"]["total_revenue_pkr"] == 50_000_000.0
        assert admin_dash["kpis"]["collected_pkr"] == 10_000_000.0
        assert len(admin_dash["charts"]) == 12

        agent1_dash = build_dashboard_payload(db, user=agent1)
        assert agent1_dash["scope"] == "agent"
        assert agent1_dash["kpis"]["active_sales"] == 1
        assert agent1_dash["kpis"]["total_revenue_pkr"] == 30_000_000.0

        buyer_dash = build_dashboard_payload(db, user=buyer)
        assert buyer_dash["scope"] == "customer"
        assert buyer_dash["kpis"]["active_sales"] == 2

    try:
        app = create_flask_app(
            Settings(app_env="test", secret_key="test-secret-key-at-least-32-chars-long", database_url="sqlite:///:memory:")
        )
        app.config["WTF_CSRF_ENABLED"] = False
        client = app.test_client()
        client.post("/login", data={"email": "admin@dash.test", "password": "StrongPass123!"})
        r_html = client.get("/dashboard")
        assert r_html.status_code == 200
        assert b"chart_sales_trend" in r_html.data
        assert b"AI Research Assistant" in r_html.data
        assert b"Real Estate Intelligence" in r_html.data
        assert b"System Architecture" in r_html.data
        assert b"floating-chat-panel" in r_html.data
        assert b"/dashboard/assistant" in r_html.data
        assert client.get("/agents").status_code == 200
        assert client.get("/reports").status_code == 200

        r_ai = client.post(
            "/dashboard/assistant",
            data={"query": "House in DHA under 4 crore"},
            headers={"HX-Request": "true"},
        )
        assert r_ai.status_code == 200
        assert b"House 1" in r_ai.data or b"Intent:" in r_ai.data

        r_ai_short = client.post(
            "/dashboard/assistant",
            data={"query": "a"},
            headers={"HX-Request": "true"},
        )
        assert r_ai_short.status_code == 200
        assert b"at least 2 characters" in r_ai_short.data

        r_csv = client.get("/dashboard/export")
        assert r_csv.status_code == 200
        assert b"total_revenue_pkr" in r_csv.data
    finally:
        fa.get_session_factory = orig_factory


def test_docker_mode_missing_locations_file_does_not_500() -> None:
    from pathlib import Path
    from unittest.mock import patch

    from app.retrieval.query_parser import parse_nl_query_deterministic

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        user = User(
            email="user@docker.test",
            full_name="Docker User",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["super_admin"].id,
            is_active=True,
            status="active",
        )
        db.add(user)
        db.commit()

    try:
        app = create_flask_app(
            Settings(app_env="test", secret_key="test-secret-key-at-least-32-chars-long", database_url="sqlite:///:memory:")
        )
        app.config["WTF_CSRF_ENABLED"] = False
        client = app.test_client()
        client.post("/login", data={"email": "user@docker.test", "password": "StrongPass123!"})

        missing = Path("/nonexistent/lahore_locations.json")
        with (
            patch("app.geo.resolver.default_locations_path", return_value=missing),
            patch("app.retrieval.query_parser.default_locations_path", return_value=missing),
        ):
            parsed = parse_nl_query_deterministic("10 marla house under 2 crore")
            assert parsed.property_type == "house"
            assert client.get("/discover").status_code == 200
            r_ai = client.post(
                "/dashboard/assistant",
                data={"query": "10 marla house under 2 crore"},
                headers={"HX-Request": "true"},
            )
            assert r_ai.status_code == 200
            assert b"Intent:" in r_ai.data
    finally:
        fa.get_session_factory = orig_factory
