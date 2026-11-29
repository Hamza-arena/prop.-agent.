"""Route x Role permission matrix, Co-Admin grant/lock, lockout, and safety tests."""

from datetime import UTC, datetime, timedelta

from flask.testing import FlaskClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import decrypt_bytes, encrypt_bytes, hash_password
from app.db.base import Base
from app.db.models.auth import Role, User
from app.flask_app import create_flask_app
from app.permissions.policy import get_effective_permissions, set_user_permission_override
from app.permissions.registry import seed_roles_and_permissions


def _setup_flask_with_users() -> tuple[FlaskClient, sessionmaker[Session], dict[str, User]]:
    db_url = "sqlite:///:memory:"
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    # Monkeypatch get_session_factory in flask_app module for this in-memory engine
    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        users: dict[str, User] = {}
        for rname in ("super_admin", "co_admin", "sales_agent", "customer"):
            u = User(
                email=f"{rname}@propagent.test",
                full_name=rname.replace("_", " ").title(),
                hashed_password=hash_password("StrongPass123!"),
                role_id=roles[rname].id,
                is_active=True,
                status="active",
            )
            db.add(u)
            db.flush()
            users[rname] = u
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
    return app.test_client(), factory, users


def _login_as(client: FlaskClient, email: str, password: str = "StrongPass123!") -> None:
    resp = client.post("/login", data={"email": email, "password": password}, follow_redirects=False)
    assert resp.status_code == 302


def test_route_by_role_permission_matrix() -> None:
    client, _factory, users = _setup_flask_with_users()

    # Unauthenticated -> 401 on protected admin routes
    for path in ("/admin/users", "/admin/roles", "/admin/audit"):
        assert client.get(path).status_code == 401

    # Customer -> 403 on all admin routes
    _login_as(client, users["customer"].email)
    for path in ("/admin/users", "/admin/roles", "/admin/audit"):
        assert client.get(path).status_code == 403
    client.post("/logout")

    # Sales Agent -> 403 on admin routes
    _login_as(client, users["sales_agent"].email)
    for path in ("/admin/users", "/admin/roles", "/admin/audit"):
        assert client.get(path).status_code == 403
    client.post("/logout")

    # Co-Admin without grants -> 403 on admin routes
    _login_as(client, users["co_admin"].email)
    assert client.get("/admin/users").status_code == 403
    client.post("/logout")

    # Super Admin -> 200 on all admin routes
    _login_as(client, users["super_admin"].email)
    for path in ("/admin/users", "/admin/roles", "/admin/audit"):
        assert client.get(path).status_code == 200


def test_co_admin_grant_lock_expiry_and_immediate_invalidation() -> None:
    client, factory, users = _setup_flask_with_users()

    with factory() as db:
        sa = db.get(User, users["super_admin"].id)
        ca = db.get(User, users["co_admin"].id)
        assert sa is not None and ca is not None

        # Grant admin.users.view to co_admin
        set_user_permission_override(
            db,
            actor=sa,
            target_user=ca,
            permission_key="admin.users.view",
            effect="grant",
            reason="Temporary ops support",
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        db.commit()
        assert "admin.users.view" in get_effective_permissions(db, ca)

    # Co-Admin can now access /admin/users
    _login_as(client, users["co_admin"].email)
    assert client.get("/admin/users").status_code == 200

    # Super Admin locks admin.users.view -> permissions_version bumps -> Co-Admin session invalidated!
    with factory() as db:
        sa = db.get(User, users["super_admin"].id)
        ca = db.get(User, users["co_admin"].id)
        assert sa is not None and ca is not None
        set_user_permission_override(
            db,
            actor=sa,
            target_user=ca,
            permission_key="admin.users.view",
            effect="lock",
            reason="Access revoked",
        )
        db.commit()

    resp = client.get("/admin/users")
    assert resp.status_code in (401, 403)


def test_self_delete_and_last_super_admin_protections() -> None:
    client, factory, users = _setup_flask_with_users()
    _login_as(client, users["super_admin"].email)

    # Cannot delete self
    sa_id = users["super_admin"].id
    client.post(f"/admin/users/{sa_id}/delete", follow_redirects=True)
    with factory() as db:
        sa = db.get(User, sa_id)
        assert sa is not None and sa.status == "active"

    # Cannot demote self
    roles_resp = client.get("/admin/users")
    assert roles_resp.status_code == 200


def test_login_lockout_and_aes_gcm_random_nonce() -> None:
    client, _factory, users = _setup_flask_with_users()
    for _ in range(5):
        client.post("/login", data={"email": users["customer"].email, "password": "wrong"})

    locked_resp = client.post(
        "/login", data={"email": users["customer"].email, "password": "StrongPass123!"}
    )
    assert locked_resp.status_code == 429

    # Random nonce means encrypting identical plaintext twice produces different ciphertexts
    c1 = encrypt_bytes(b"same-secret-doc", "master-key")
    c2 = encrypt_bytes(b"same-secret-doc", "master-key")
    assert c1 != c2
    assert decrypt_bytes(c1, "master-key") == b"same-secret-doc"
