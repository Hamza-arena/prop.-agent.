"""Tests for Flask /health endpoint and deterministic LLM fallback mode."""

from app.core.config import Settings
from app.flask_app import create_flask_app
from app.llm.factory import get_llm_client


def test_health_endpoint_works_without_llm_key() -> None:
    app = create_flask_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
            gemini_api_key="",
        )
    )
    client = app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"
    assert "X-Trace-ID" in resp.headers
    assert get_llm_client(Settings(llm_provider="none")).provider_name == "fallback"
