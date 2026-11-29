"""Tests for Phase 3 multi-city onboarding, deactivation, searchability, and valuation gating."""

import io

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.search import SearchAgent
from app.agents.valuation import ValuationAgent
from app.core.config import Settings
from app.core.security import hash_password
from app.data_pipeline.pipeline import ingest_listings
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.geo import City
from app.db.models.listings import DataSource
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions
from app.schemas.valuation import ValuationRequest


def test_city_onboarding_search_deactivation_and_valuation_gating() -> None:
    db_url = "sqlite:///:memory:"
    engine = create_engine(
        db_url, connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        sa_role = db.scalar(select(Role).where(Role.name == "super_admin"))
        assert sa_role is not None
        db.add(
            User(
                email="sa@city.test",
                full_name="Super Admin",
                hashed_password=hash_password("StrongPass123!"),
                role_id=sa_role.id,
                is_active=True,
                status="active",
            )
        )
        db.commit()

    app = create_flask_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url=db_url,
        )
    )
    app.config["WTF_CSRF_ENABLED"] = False
    fa.get_session_factory = orig_factory
    client = app.test_client()

    # 1. Admin creates Islamabad via UI & imports areas CSV
    client.post("/login", data={"email": "sa@city.test", "password": "StrongPass123!"})
    client.post(
        "/admin/cities/create",
        data={
            "name": "Islamabad",
            "province": "ICT",
            "min_comps_for_valuation": "5",
            "default_commission_pct": "1.0",
            "status": "active",
        },
    )
    csv_data = (
        "canonical_code,name,phase,marla_sqft,aliases\n"
        "ISB-F10,Sector F-10,Main,272.25,F-10 Islamabad|Sector F-10 Islamabad\n"
    )
    client.post(
        "/admin/cities/1/import-areas",
        data={"file": (io.BytesIO(csv_data.encode("utf-8")), "isb_areas.csv")},
    )

    # 2. Ingest 2 listings in Islamabad -> searchable immediately, but valuation gated (< 5 comps)
    with factory() as db:
        src = DataSource(
            name="ISB Test",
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
                    "title": "10 Marla House in F-10 Islamabad",
                    "property_type": "house",
                    "purpose": "sale",
                    "price": "7.5 crore",
                    "area_value": 10,
                    "area_unit": "marla",
                    "location": "F-10 Islamabad",
                }
            ],
            source=src,
        )
        db.commit()

        s_res = SearchAgent().run(db, query="house in F-10 Islamabad")
        assert s_res.status == "ok"
        assert s_res.result is not None and s_res.result.total_matches == 1

        pid = s_res.result.items[0].property_id
        v_res = ValuationAgent().run(db, request=ValuationRequest(property_id=pid))
        assert v_res.status == "insufficient_evidence"
        assert any("Insufficient data for this city/area" in w for w in v_res.warnings)

    # 3. Deactivate Islamabad -> hidden from public search while data remains
    client.post("/admin/cities/1/toggle")
    with factory() as db:
        city = db.get(City, 1)
        assert city is not None and city.status == "inactive"
        s_after = SearchAgent().run(db, query="house in F-10 Islamabad")
        assert s_after.status == "insufficient_evidence"
