"""End-to-end Flask user journey test."""

import io

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.listings import Property
from app.flask_app import create_flask_app
from app.ml.training import train_valuation_models
from app.permissions.registry import seed_roles_and_permissions


def test_full_flask_user_journey() -> None:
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
        seed_database(db, count=200, seed=42)
        train_valuation_models(db, save_artifact=True)
        prop = db.scalar(select(Property).where(Property.purpose == "sale"))
        assert prop is not None
        pid = prop.id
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

    # 1. Health
    assert client.get("/health").status_code == 200

    # 2. Register & Login
    assert (
        client.post(
            "/register",
            data={
                "email": "journey@example.com",
                "full_name": "Journey User",
                "password": "Password123!",
            },
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/login",
            data={"email": "journey@example.com", "password": "Password123!"},
        ).status_code
        == 302
    )

    # 3. Discover -> Detail -> Compare -> Simulator -> Assistant
    assert client.get("/discover?q=DHA").status_code == 200
    assert client.get(f"/properties/{pid}").status_code == 200
    assert client.get(f"/compare?ids={pid},{pid}").status_code == 200
    assert client.post("/simulator", data={"purchase_price_pkr": "40000000"}).status_code == 200
    assert client.post("/assistant", data={"query": "10 marla house in DHA Phase 6"}).status_code == 200

    # 4. Document Upload + Delete
    up = client.post(
        "/documents",
        data={
            "consent_granted": "1",
            "document_type": "allotment_letter",
            "file": (io.BytesIO(b"Owner: Test\nPlot No: 12"), "sample.txt"),
        },
        follow_redirects=True,
    )
    assert up.status_code == 200
    assert b"sample.txt" in up.data

    # 5. Generate & Download PDF Report
    client.post(
        "/reports/generate",
        data={"title": "E2E Flask Report", "format": "pdf"},
    )
    dl = client.get("/reports/1/download")
    assert dl.status_code == 200
    assert dl.data.startswith(b"%PDF-1.4")
