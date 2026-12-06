"""Tests for UI design system foundation, styleguide gating, and template guardrails."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import scripts.ui_check as ui_check
from app.core.config import Settings
from app.flask_app import create_flask_app


def test_ui_check_guardrail_and_styleguide_env_gating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert ui_check.main() == 0

    engine = create_engine("sqlite:///:memory:")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("app.flask_app.get_session_factory", lambda _url: factory)
    try:
        dev_app = create_flask_app(
            Settings(
                app_env="test",
                debug=False,
                secret_key="test-secret-key-at-least-32-chars-long",
                database_url="sqlite:///:memory:",
            )
        )
        dev_client = dev_app.test_client()
        r_dev = dev_client.get("/dev/styleguide")
        assert r_dev.status_code == 200
        assert b"Design system styleguide" in r_dev.data
        assert b"price-band" in r_dev.data

        r_tokens = dev_client.get("/static/css/tokens.css")
        assert r_tokens.status_code == 200
        assert b"#F2F4EF" in r_tokens.data

        prod_app = create_flask_app(
            Settings(
                app_env="production",
                debug=False,
                secret_key="prod-secret-key-at-least-32-chars-long-123456",
                database_url="postgresql+psycopg://u:p@localhost:5432/db",
            )
        )
        prod_client = prod_app.test_client()
        r_prod = prod_client.get("/dev/styleguide", headers={"X-Forwarded-Proto": "https"})
        assert r_prod.status_code == 404
    finally:
        engine.dispose()
