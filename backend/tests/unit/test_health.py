"""Tests for /api/v1/health endpoint."""

import httpx
import pytest

from app.core.config import Settings
from app.main import create_app


@pytest.mark.asyncio
async def test_health_endpoint_works_without_llm_key() -> None:
    """Health endpoint must return 200 OK in deterministic fallback mode without LLM keys."""
    app = create_app(Settings(llm_provider="none", gemini_api_key=""))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_provider"] == "fallback"
    assert body["llm_fallback_mode"] is True
    assert "decision_support" in body["disclaimers"]
    assert "X-Trace-ID" in resp.headers
