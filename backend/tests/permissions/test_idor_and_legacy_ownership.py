"""IDOR, ownership, unauthenticated denial, and audit-anonymization tests in Flask."""

import io

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import AuditLog
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions


def test_flask_idor_and_audit_anonymization() -> None:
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

    # Unauthenticated requests denied (401)
    assert client.get("/documents").status_code == 401
    assert client.get("/settings").status_code == 401

    # Register User A & User B
    client.post(
        "/register",
        data={"email": "a@example.com", "full_name": "User A", "password": "Password123!"},
    )
    client.post(
        "/register",
        data={"email": "b@example.com", "full_name": "User B", "password": "Password123!"},
    )

    # User A uploads doc & generates report
    client.post("/login", data={"email": "a@example.com", "password": "Password123!"})
    client.post(
        "/documents",
        data={
            "consent_granted": "1",
            "document_type": "allotment_letter",
            "file": (io.BytesIO(b"Owner: A"), "a_secret.txt"),
        },
    )
    client.post("/reports/generate", data={"title": "A Report", "format": "html"})
    client.post("/logout")

    # User B cannot see A's doc, delete A's doc, or download A's report
    client.post("/login", data={"email": "b@example.com", "password": "Password123!"})
    assert b"a_secret.txt" not in client.get("/documents").data
    client.post("/documents/1/delete")
    assert client.get("/reports/1/download").status_code == 404
    client.post("/logout")

    # User A deletes account -> audit_log row is anonymized, NOT deleted
    client.post("/login", data={"email": "a@example.com", "password": "Password123!"})
    client.post("/account/delete-my-data")

    with factory() as db:
        total_audits = db.scalar(select(func.count(AuditLog.id)))
        assert total_audits is not None and total_audits >= 2
        anon_rows = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "user_registered", AuditLog.user_id.is_(None)
            )
        )
        assert anon_rows == 1
