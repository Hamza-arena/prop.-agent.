"""Tests for the idempotent `flask create-superadmin` CLI and /admin RBAC enforcement."""

from pytest import MonkeyPatch
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.db.base import Base
from app.db.models.auth import AuditLog, Role, User
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions


def test_create_superadmin_cli_promote_create_idempotent_and_rbac(monkeypatch: MonkeyPatch) -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    try:
        with factory() as db:
            seed_roles_and_permissions(db)
            cust_role = db.scalar(select(Role).where(Role.name == "customer"))
            assert cust_role is not None
            existing = User(
                email="hamzaabubaker427@gmail.com",
                full_name="Hamza",
                hashed_password=hash_password("ExistingUserPass123!"),
                role_id=cust_role.id,
                is_active=True,
                status="active",
                permissions_version=1,
            )
            db.add(existing)
            db.commit()
            orig_hash = existing.hashed_password

        app = create_flask_app(
            Settings(app_env="test", debug=False, secret_key="test-secret-key-at-least-32-chars-long", database_url="sqlite:///:memory:")
        )
        app.config["WTF_CSRF_ENABLED"] = False
        runner = app.test_cli_runner()

        # 1. --password option must not exist
        bad_opt = runner.invoke(args=["create-superadmin", "--email", "x@y.com", "--password", "SomeLongPassword123!"])
        assert bad_opt.exit_code != 0

        # 2. Promote existing user (password untouched, permissions_version incremented, audit logged)
        res_promote = runner.invoke(args=["create-superadmin", "--email", "hamzaabubaker427@gmail.com"])
        assert res_promote.exit_code == 0
        assert "Super Admin promoted" in res_promote.output

        with factory() as db:
            u = db.scalar(select(User).where(User.email == "hamzaabubaker427@gmail.com"))
            assert u is not None
            sa_role = db.scalar(select(Role).where(Role.name == "super_admin"))
            assert sa_role is not None and u.role_id == sa_role.id
            assert u.permissions_version == 2
            assert u.hashed_password == orig_hash
            audits = list(
                db.scalars(select(AuditLog).where(AuditLog.action == "superadmin_created_or_promoted")).all()
            )
            assert len(audits) == 1
            assert audits[0].before_json == {"role": "customer", "actor": "cli"}
            assert audits[0].after_json == {"role": "super_admin", "actor": "cli"}

        # 3. Duplicate run is idempotent (no duplicate audit row)
        res_dup = runner.invoke(args=["create-superadmin", "--email", "hamzaabubaker427@gmail.com"])
        assert res_dup.exit_code == 0
        assert "already super admin" in res_dup.output.lower()
        with factory() as db:
            audits = list(
                db.scalars(select(AuditLog).where(AuditLog.action == "superadmin_created_or_promoted")).all()
            )
            assert len(audits) == 1

        # 4. Weak password (<12 chars) rejected via getpass
        monkeypatch.setattr("getpass.getpass", lambda _prompt="": "Short123!")
        res_weak = runner.invoke(args=["create-superadmin", "--email", "newadmin@prop.test"])
        assert res_weak.exit_code != 0
        assert "12 characters" in res_weak.output

        # 5. Create new user via mocked getpass (argon2id hashed, password never in output/audit)
        secret_pw = "VeryStrongSecretPass99!"
        monkeypatch.setattr("getpass.getpass", lambda _prompt="": secret_pw)
        res_new = runner.invoke(args=["create-superadmin", "--email", "newadmin@prop.test", "--name", "New Admin"])
        assert res_new.exit_code == 0
        assert secret_pw not in res_new.output
        with factory() as db:
            nu = db.scalar(select(User).where(User.email == "newadmin@prop.test"))
            assert nu is not None
            assert nu.hashed_password.startswith("$argon2")
            ok, _ = verify_password(secret_pw, nu.hashed_password)
            assert ok is True
            audits = list(
                db.scalars(select(AuditLog).where(AuditLog.action == "superadmin_created_or_promoted")).all()
            )
            assert len(audits) == 2
            assert secret_pw not in str(audits[-1].after_json)

        # 6. /admin access checks: anonymous -> 401, promoted super_admin -> 200
        client = app.test_client()
        assert client.get("/admin/users").status_code == 401
        client.post("/login", data={"email": "hamzaabubaker427@gmail.com", "password": "ExistingUserPass123!"})
        assert client.get("/admin/users").status_code == 200
    finally:
        fa.get_session_factory = orig_factory
