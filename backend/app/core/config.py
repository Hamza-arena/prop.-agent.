"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PropAgent AI"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False

    @field_validator("debug", mode="before")
    @classmethod
    def _coerce_debug(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.strip().lower() in {"1", "true", "yes", "on", "debug"}
        return bool(v)
    log_level: str = "INFO"
    secret_key: str = "change-me-in-production-use-a-long-random-string"
    field_encryption_key: str = ""
    document_encryption_key: str = ""
    session_idle_minutes: int = 30
    session_absolute_hours: int = 12
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+psycopg://propagent:propagent_dev_password@localhost:5432/propagent"
    redis_url: str = "redis://localhost:6379/0"

    llm_provider: Literal["gemini", "openai", "ollama", "none"] = "none"
    llm_model: str = "gemini-2.0-flash"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)

    stale_listing_days: int = Field(default=30, ge=1)
    default_city: str = "Lahore"
    ml_lite_mode: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


def validate_production_settings(cfg: Settings) -> None:
    """Refuse to start in production with weak/default secrets, debug=True, or SQLite."""
    if cfg.app_env != "production":
        return
    if cfg.debug:
        raise RuntimeError("Production startup blocked: DEBUG must be False in production.")
    if (
        not cfg.secret_key
        or cfg.secret_key.startswith("change-me")
        or len(cfg.secret_key) < 32
    ):
        raise RuntimeError(
            "Production startup blocked: SECRET_KEY must be a strong >= 32-char secret."
        )
    if cfg.database_url.strip().lower().startswith("sqlite"):
        raise RuntimeError("Production startup blocked: SQLite is not permitted in production.")
