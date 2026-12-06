"""Phase 13 tests: OWASP security headers, /health, /ready, /system/metrics, and 99.5% SLO load smoke."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.main import create_app


def _setup_hardened_app() -> TestClient:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            field_encryption_key="test-field-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app)


def test_owasp_headers_health_ready_metrics_and_slo_smoke() -> None:
    client = _setup_hardened_app()

    # OWASP security headers + trace ID
    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert health.headers["X-Trace-ID"]

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    metrics = client.get("/api/v1/system/metrics")
    assert metrics.status_code == 200
    m_data = metrics.json()
    assert m_data["slo_availability_target_pct"] == 99.5
    assert m_data["owasp_headers_enabled"] is True
    assert len(m_data["separate_model_registries"]) == 4

    # Load / SLO smoke across 30 requests (must achieve >= 99.5% success)
    ok_count = 0
    total = 30
    for _ in range(total):
        r = client.get("/health")
        if r.status_code == 200:
            ok_count += 1
    assert (ok_count / total) >= 0.995
