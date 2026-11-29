"""Tests for Phase 8: 77+ table count, generic Admin CRUD, and append-only protection."""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.auth import Role, User
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions
from app.web.admin_crud import APPEND_ONLY_TABLES


def test_table_count_and_admin_crud_rbac() -> None:
    assert len(Base.metadata.tables) >= 77
    for t in APPEND_ONLY_TABLES:
        assert t in Base.metadata.tables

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
            email="admin@crud.test",
            full_name="Admin",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["super_admin"].id,
            is_active=True,
            status="active",
        )
        cust = User(
            email="cust@crud.test",
            full_name="Customer",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["customer"].id,
            is_active=True,
            status="active",
        )
        db.add_all([admin, cust])
        db.commit()

    try:
        app = create_flask_app(
            Settings(app_env="test", secret_key="test-secret-key-at-least-32-chars-long", database_url="sqlite:///:memory:")
        )
        app.config["WTF_CSRF_ENABLED"] = False
        client = app.test_client()

        # Customer blocked (403)
        client.post("/login", data={"email": "cust@crud.test", "password": "StrongPass123!"})
        assert client.get("/admin/crud/app_settings").status_code == 403
        client.post("/logout")

        # Super Admin can view, create, and delete in app_settings, but cannot delete audit_log
        client.post("/login", data={"email": "admin@crud.test", "password": "StrongPass123!"})
        assert client.get("/admin/crud").status_code == 200
        r_create = client.post(
            "/admin/crud/app_settings/create",
            data={"payload_json": '{"key": "site_banner", "value_json": {"enabled": true}, "description": "test"}'},
            follow_redirects=True,
        )
        assert r_create.status_code == 200
        assert b"site_banner" in r_create.data

        r_audit_del = client.post("/admin/crud/audit_log/1/delete", follow_redirects=True)
        assert b"append-only" in r_audit_del.data
    finally:
        fa.get_session_factory = orig_factory
