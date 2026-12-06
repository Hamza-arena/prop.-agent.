"""Runtime checks for FastAPI liveness, readiness, and trace propagation."""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.engine import URL

from app.core.config import Settings
from app.main import create_app


def _test_settings(database_url: str = "sqlite:///:memory:") -> Settings:
    return Settings(
        app_env="test",
        secret_key="test-secret-key-at-least-32-characters-long",
        database_url=database_url,
        llm_provider="none",
        gemini_api_key="",
        cors_origins="http://localhost:3000",
    )


def test_fastapi_health_works_without_database_and_propagates_trace_id() -> None:
    with TestClient(create_app(_test_settings("sqlite:///missing-parent/db.sqlite"))) as client:
        response = client.get(
            "/health", headers={"X-Trace-ID": "f15e5e12-fd1c-4c29-a0be-03d5c4748f06"}
        )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "PropAgent AI",
        "version": "2.4.3",
        "trace_id": "f15e5e12-fd1c-4c29-a0be-03d5c4748f06",
    }
    assert response.headers["X-Trace-ID"] == response.json()["trace_id"]


def test_fastapi_health_replaces_malformed_trace_id() -> None:
    with TestClient(create_app(_test_settings())) as client:
        response = client.get("/health", headers={"X-Trace-ID": "not-a-uuid"})

    assert response.status_code == 200
    assert response.json()["trace_id"] == response.headers["X-Trace-ID"]
    UUID(response.json()["trace_id"])


def test_fastapi_readiness_checks_database_and_openapi_exposes_typed_responses() -> None:
    with TestClient(create_app(_test_settings())) as client:
        ready = client.get("/ready")
        openapi = client.get("/openapi.json").json()

    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database"] is True
    assert openapi["paths"]["/health"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]["$ref"] == "#/components/schemas/HealthResponse"


def test_fastapi_readiness_returns_degraded_when_database_is_unavailable() -> None:
    database_url = URL.create(
        "sqlite", database=f".phase0-missing-{uuid4().hex}/database.sqlite"
    ).render_as_string(hide_password=False)
    with TestClient(create_app(_test_settings(database_url))) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] is False


def test_fastapi_cors_allows_only_configured_frontend_origin() -> None:
    with TestClient(create_app(_test_settings())) as client:
        allowed = client.options(
            "/health",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        rejected = client.options(
            "/health",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "Access-Control-Allow-Origin" not in rejected.headers
