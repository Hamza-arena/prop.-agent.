"""IDOR, ownership, unauthenticated denial, and audit-anonymization tests (R-03, R-04, R-07)."""

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models.auth import AuditLog
from app.db.session import get_db
from app.main import create_app


@pytest.mark.asyncio
async def test_idor_and_audit_anonymization() -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    app = create_app()

    def override_get_db() -> Session:  # type: ignore[misc]
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Unauthenticated requests denied (401)
        assert (await client.get("/api/v1/documents")).status_code == 401
        assert (await client.get("/api/v1/reports")).status_code == 401
        assert (await client.get("/api/v1/saved-properties")).status_code == 401

        # Register User A and User B
        r_a = await client.post(
            "/api/v1/auth/register",
            json={"email": "a@example.com", "password": "Password123!", "full_name": "User A"},
        )
        r_b = await client.post(
            "/api/v1/auth/register",
            json={"email": "b@example.com", "password": "Password123!", "full_name": "User B"},
        )
        h_a = {"Authorization": f"Bearer {r_a.json()['access_token']}"}
        h_b = {"Authorization": f"Bearer {r_b.json()['access_token']}"}

        # User A uploads doc & creates report
        up = await client.post(
            "/api/v1/documents/upload",
            headers=h_a,
            data={"consent_granted": "true", "document_type": "allotment_letter"},
            files={"file": ("a.txt", b"Owner: A", "text/plain")},
        )
        doc_id = up.json()["document_id"]
        rep = await client.post(
            "/api/v1/reports",
            headers=h_a,
            json={"title": "A Report", "summary": "Secret A summary", "format": "html"},
        )
        rep_id = rep.json()["id"]

        # User B cannot list, delete, or download User A's resources (IDOR blocked)
        assert (await client.get("/api/v1/documents", headers=h_b)).json() == []
        assert (await client.delete(f"/api/v1/documents/{doc_id}", headers=h_b)).status_code == 404
        assert (await client.get(f"/api/v1/reports/{rep_id}/download", headers=h_b)).status_code == 404

        # User A deletes account -> audit_log row is anonymized, NOT deleted
        del_me = await client.delete("/api/v1/auth/me", headers=h_a)
        assert del_me.status_code == 200

    with factory() as db:
        total_audits = db.scalar(select(func.count(AuditLog.id)))
        assert total_audits is not None and total_audits >= 2
        # User A's audit row still exists with user_id anonymized to None
        anon_rows = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "user_registered", AuditLog.user_id.is_(None)
            )
        )
        assert anon_rows == 1
