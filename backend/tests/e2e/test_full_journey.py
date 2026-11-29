"""End-to-end API journey test (health -> search -> detail -> valuation -> compare -> simulate -> research -> doc -> report)."""

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.ml.training import train_valuation_models


@pytest.mark.asyncio
async def test_full_api_user_journey() -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with factory() as seed_db:
        seed_database(seed_db, count=250, seed=42)
        train_valuation_models(seed_db, save_artifact=True)
        seed_db.commit()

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
        # 1. Health
        h = await client.get("/api/v1/health")
        assert h.status_code == 200

        # 2. Search
        s = await client.post("/api/v1/search", json={"query": "house in DHA Phase 6", "limit": 5})
        assert s.status_code == 200
        items = s.json()["result"]["items"]
        assert len(items) >= 2
        pid1, pid2 = items[0]["property_id"], items[1]["property_id"]

        # 3. Detail & Valuation
        d = await client.get(f"/api/v1/properties/{pid1}")
        assert d.status_code == 200
        v = await client.get(f"/api/v1/properties/{pid1}/valuation")
        assert v.status_code == 200
        assert v.json()["result"]["estimate_pkr"] > 0

        # 4. Compare
        cmp_res = await client.post("/api/v1/compare", json={"property_ids": [pid1, pid2]})
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["properties"]) == 2

        # 5. Investment Simulate
        sim = await client.post(
            "/api/v1/investment/simulate",
            json={"property_id": pid1, "purchase_price_pkr": items[0]["price_pkr"]},
        )
        assert sim.status_code == 200
        assert "gross_yield_pct" in sim.json()["result"]

        # 6. Research Assistant
        res = await client.post(
            "/api/v1/research",
            json={"query": "10 marla house in DHA Phase 6 with valuation and yield"},
        )
        assert res.status_code == 200
        assert res.json()["verifier_passed"] is True

        # 0. Register user for authenticated document/report steps
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": "e2e@example.com", "password": "Password123!", "full_name": "E2E User"},
        )
        assert reg.status_code == 200
        auth_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 7. Document Upload + Hard Delete
        up = await client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={"consent_granted": "true", "document_type": "allotment_letter"},
            files={"file": ("sample.txt", b"Owner: Test\nPlot No: 12\nSociety: DHA", "text/plain")},
        )
        assert up.status_code == 200
        doc_id = up.json()["document_id"]
        dl = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert dl.status_code == 200

        # 8. Report Generate + Download
        rep = await client.post(
            "/api/v1/reports",
            headers=auth_headers,
            json={
                "title": "E2E Journey Report",
                "summary": "Verified E2E journey summary.",
                "format": "pdf",
                "evidence_ids": [f"prop:{pid1}"],
            },
        )
        assert rep.status_code == 200
        dl_rep = await client.get(rep.json()["download_url"], headers=auth_headers)
        assert dl_rep.status_code == 200
        assert dl_rep.content.startswith(b"%PDF-1.4")
