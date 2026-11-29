"""Flask parity tests covering all ported routes, permissions, and owner scoping."""

import io

from flask.testing import FlaskClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.listings import Property
from app.flask_app import create_flask_app
from app.ml.training import train_valuation_models
from app.permissions.registry import seed_roles_and_permissions


def _setup_seeded_flask() -> tuple[FlaskClient, sessionmaker[Session], dict[str, User], int]:
    db_url = "sqlite:///:memory:"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        seed_database(db, count=120, seed=42)
        train_valuation_models(db, save_artifact=True)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        users: dict[str, User] = {}
        for rname, email in (
            ("super_admin", "sa@test.local"),
            ("customer", "cust1@test.local"),
        ):
            u = User(
                email=email,
                full_name=rname,
                hashed_password=hash_password("StrongPass123!"),
                role_id=roles[rname].id,
                is_active=True,
                status="active",
            )
            db.add(u)
            db.flush()
            users[rname] = u
        u2 = User(
            email="cust2@test.local",
            full_name="Customer 2",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["customer"].id,
            is_active=True,
            status="active",
        )
        db.add(u2)
        db.flush()
        users["customer2"] = u2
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
    return app.test_client(), factory, users, pid


def _login(client: FlaskClient, email: str) -> None:
    r = client.post("/login", data={"email": email, "password": "StrongPass123!"})
    assert r.status_code == 302


def test_flask_portal_and_admin_parity() -> None:
    client, _factory, users, pid = _setup_seeded_flask()

    # Unauthenticated -> 401 on portal & admin
    assert client.get("/discover").status_code == 401
    assert client.get("/admin/ingestion").status_code == 401

    # Customer can access portal routes
    _login(client, users["customer"].email)
    assert client.get("/dashboard").status_code == 200
    assert client.get("/discover?q=DHA").status_code == 200
    assert client.get(f"/properties/{pid}").status_code == 200
    assert client.get(f"/compare?ids={pid},{pid}").status_code == 200
    assert client.get("/simulator").status_code == 200
    assert client.post("/simulator", data={"purchase_price_pkr": "30000000"}).status_code == 200
    assert client.get("/assistant").status_code == 200
    assert client.post("/assistant", data={"query": "10 marla house in DHA Phase 6"}).status_code == 200
    assert client.get("/documents").status_code == 200

    # Upload doc & generate PDF report as customer 1
    up = client.post(
        "/documents",
        data={
            "consent_granted": "1",
            "document_type": "allotment_letter",
            "file": (io.BytesIO(b"Owner: Test\nPlot No: 12"), "test.txt"),
        },
        follow_redirects=True,
    )
    assert up.status_code == 200
    assert b"test.txt" in up.data

    rep = client.post(
        "/reports/generate",
        data={"title": "Customer 1 Report", "format": "pdf"},
        follow_redirects=True,
    )
    assert rep.status_code == 200
    assert b"Customer 1 Report" in rep.data

    # Customer cannot access admin ingestion/review-queue/models
    assert client.get("/admin/ingestion").status_code == 403
    assert client.get("/admin/review-queue").status_code == 403
    assert client.get("/admin/models").status_code == 403
    client.post("/logout")

    # Customer 2 cannot see Customer 1's docs or download Customer 1's report
    _login(client, users["customer2"].email)
    docs_c2 = client.get("/documents")
    assert b"test.txt" not in docs_c2.data
    assert client.get("/reports/1/download").status_code == 404
    client.post("/logout")

    # Super Admin can access ingestion, review-queue, models
    _login(client, users["super_admin"].email)
    assert client.get("/admin/ingestion").status_code == 200
    assert client.get("/admin/review-queue").status_code == 200
    assert client.get("/admin/models").status_code == 200
