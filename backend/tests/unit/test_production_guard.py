"""Unit tests for production startup guard."""

import pytest

from app.core.config import Settings, validate_production_settings


def test_production_guard_blocks_default_secret_debug_and_sqlite() -> None:
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_production_settings(
            Settings(
                app_env="production",
                secret_key="change-me-in-production-use-a-long-random-string",
                database_url="postgresql+psycopg://u:p@db:5432/propagent",
            )
        )

    with pytest.raises(RuntimeError, match="DEBUG"):
        validate_production_settings(
            Settings(
                app_env="production",
                debug=True,
                secret_key="a" * 40,
                database_url="postgresql+psycopg://u:p@db:5432/propagent",
            )
        )

    with pytest.raises(RuntimeError, match="SQLite"):
        validate_production_settings(
            Settings(
                app_env="production",
                debug=False,
                secret_key="a" * 40,
                database_url="sqlite:///./prod.db",
            )
        )


def test_production_guard_allows_valid_production_config() -> None:
    validate_production_settings(
        Settings(
            app_env="production",
            debug=False,
            secret_key="x" * 48,
            database_url="postgresql+psycopg://u:p@db:5432/propagent",
        )
    )
