"""Liveness and readiness endpoints."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from redis import Redis
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.core.disclaimers import get_standard_disclaimers
from app.llm.factory import get_llm_client

router = APIRouter()


class HealthResponse(BaseModel):
    """Liveness payload."""

    status: Literal["ok"]
    app_name: str
    environment: str
    llm_provider: str
    llm_fallback_mode: bool
    disclaimers: dict[str, str]


class DependencyStatus(BaseModel):
    """Individual dependency readiness check."""

    status: Literal["ok", "unavailable"]
    detail: str | None = None


class ReadyResponse(BaseModel):
    """Readiness payload."""

    status: Literal["ready", "degraded"]
    database: DependencyStatus
    redis: DependencyStatus


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness probe (does not require external DB/Redis/LLM)."""
    settings = get_settings()
    llm_client = get_llm_client(settings)
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        llm_provider=llm_client.provider_name,
        llm_fallback_mode=(llm_client.provider_name == "fallback"),
        disclaimers=get_standard_disclaimers(),
    )


@router.get("/ready", response_model=ReadyResponse)
async def ready() -> ReadyResponse:
    """Readiness probe checking PostgreSQL and Redis connectivity."""
    settings = get_settings()

    db_status = DependencyStatus(status="ok")
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
    except Exception as exc:
        db_status = DependencyStatus(status="unavailable", detail=exc.__class__.__name__)

    redis_status = DependencyStatus(status="ok")
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        client.ping()
        client.close()
    except Exception as exc:
        redis_status = DependencyStatus(status="unavailable", detail=exc.__class__.__name__)

    overall: Literal["ready", "degraded"] = (
        "ready"
        if db_status.status == "ok" and redis_status.status == "ok"
        else "degraded"
    )
    return ReadyResponse(status=overall, database=db_status, redis=redis_status)
