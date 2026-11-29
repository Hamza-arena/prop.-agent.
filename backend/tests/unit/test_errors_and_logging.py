"""Tests for Flask trace_id propagation and custom error pages."""

from app.core.config import Settings
from app.flask_app import create_flask_app


def test_trace_id_propagated_and_404_rendered() -> None:
    app = create_flask_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
        )
    )
    client = app.test_client()
    resp = client.get("/nonexistent-page", headers={"X-Trace-ID": "trace-abc-123"})
    assert resp.status_code == 404
    assert resp.headers["X-Trace-ID"] == "trace-abc-123"
    assert b"Page Not Found" in resp.data
