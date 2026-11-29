"""Characterization tests pinning HTTP status codes and shapes for all 13 FastAPI routers."""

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
async def test_all_13_router_contracts() -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with factory() as seed_db:
        seed_database(seed_db, count=120, seed=42)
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
        # 1. health
        r_health = await client.get("/api/v1/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # 2. coverage
        r_cov = await client.get("/api/v1/coverage")
        assert r_cov.status_code == 200
        assert "total_properties" in r_cov.json()

        # 3. admin
        r_src = await client.get("/api/v1/admin/sources")
        assert r_src.status_code == 200
        assert isinstance(r_src.json(), list)
        r_rq = await client.get("/api/v1/admin/review-queue")
        assert r_rq.status_code == 200
        r_mod = await client.get("/api/v1/admin/models")
        assert r_mod.status_code == 200

        # 4. search + property detail
        r_search = await client.post("/api/v1/search", json={"query": "house in DHA", "limit": 5})
        assert r_search.status_code == 200
        items = r_search.json()["result"]["items"]
        assert len(items) >= 2
        pid1, pid2 = items[0]["property_id"], items[1]["property_id"]

        r_detail = await client.get(f"/api/v1/properties/{pid1}")
        assert r_detail.status_code == 200
        assert r_detail.json()["id"] == pid1

        # 5. valuation
        r_val = await client.get(f"/api/v1/properties/{pid1}/valuation")
        assert r_val.status_code == 200
        assert "estimate_pkr" in r_val.json()["result"]

        # 6. investment
        r_inv = await client.post(
            "/api/v1/investment/simulate",
            json={"property_id": pid1, "purchase_price_pkr": items[0]["price_pkr"]},
        )
        assert r_inv.status_code == 200
        assert "gross_yield_pct" in r_inv.json()["result"]
        r_cp = await client.get("/api/v1/cost-profiles")
        assert r_cp.status_code == 200

        # 7. compare
        r_cmp = await client.post("/api/v1/compare", json={"property_ids": [pid1, pid2]})
        assert r_cmp.status_code == 200
        assert len(r_cmp.json()["properties"]) == 2

        # 8. research
        r_res = await client.post("/api/v1/research", json={"query": "house in DHA Phase 6"})
        assert r_res.status_code == 200
        assert "summary" in r_res.json()

        # 9. feedback
        r_fb = await client.post("/api/v1/feedback", json={"rating": 1, "reason": "helpful"})
        assert r_fb.status_code == 200

        # 13. auth (register first so user-owned routes authenticate)
        r_reg = await client.post(
            "/api/v1/auth/register",
            json={"email": "char@example.com", "password": "Password123!", "full_name": "Char User"},
        )
        assert r_reg.status_code == 200
        token = r_reg.json()["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}
        r_me = await client.get("/api/v1/auth/me", headers=auth_headers)
        assert r_me.status_code == 200

        # 10. documents + risk
        r_risk = await client.get(f"/api/v1/properties/{pid1}/risk")
        assert r_risk.status_code == 200
        r_doc = await client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={"consent_granted": "true", "document_type": "allotment_letter"},
            files={"file": ("doc.txt", b"Owner: Ali\nPlot No: 10", "text/plain")},
        )
        assert r_doc.status_code == 200

        # 11. reports
        r_rep = await client.post(
            "/api/v1/reports",
            headers=auth_headers,
            json={"title": "Char Report", "summary": "Summary text", "format": "html"},
        )
        assert r_rep.status_code == 200

        # 12. watchlist
        r_sp = await client.post(
            "/api/v1/saved-properties",
            headers=auth_headers,
            json={"property_id": pid1},
        )
        assert r_sp.status_code == 200
        r_al = await client.get("/api/v1/alerts", headers=auth_headers)
        assert r_al.status_code == 200
