"""FastAPI application entrypoint for the PropAgent v2.4.3 API foundation."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint

from app.api.v2.admin_data import router as admin_data_v2_router
from app.api.v2.auth import router as auth_v2_router
from app.api.v2.chat import router as chat_v2_router
from app.api.v2.investment import router as investment_v2_router
from app.api.v2.product import router as product_v2_router
from app.api.v2.properties import router as properties_v2_router
from app.api.v2.research import router as research_v2_router
from app.api.v2.risk import router as risk_v2_router
from app.api.v2.system import router as system_v2_router
from app.api.v2.users import router as users_v2_router
from app.api.v2.valuation import router as valuation_v2_router
from app.contracts.responses import HealthResponse, ReadinessResponse
from app.core.config import Settings, get_settings, validate_production_settings
from app.db.session import get_engine

logger = logging.getLogger(__name__)
API_VERSION = "2.4.3"


def _trace_id(request: Request) -> str:
    supplied = request.headers.get("X-Trace-ID", "")
    if supplied:
        try:
            return str(UUID(supplied))
        except ValueError:
            pass
    return str(uuid4())


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Build the API application with isolated settings and database resources."""
    cfg = settings_override or get_settings()
    validate_production_settings(cfg)
    engine = get_engine(cfg.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    application = FastAPI(
        title=cfg.app_name,
        version=API_VERSION,
        debug=cfg.debug and cfg.app_env != "production",
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.state.engine = engine
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=["Content-Type", "X-Trace-ID", "X-CSRF-Token"],
    )

    @application.exception_handler(HTTPException)
    async def problem_http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={
                "type": f"https://httpstatuses.com/{exc.status_code}",
                "title": "Request Error",
                "status": exc.status_code,
                "detail": str(exc.detail),
                "trace_id": trace_id,
            },
        )

    application.include_router(auth_v2_router)
    application.include_router(users_v2_router)
    application.include_router(admin_data_v2_router)
    application.include_router(properties_v2_router)
    application.include_router(chat_v2_router)
    application.include_router(valuation_v2_router)
    application.include_router(investment_v2_router)
    application.include_router(research_v2_router)
    application.include_router(risk_v2_router)
    application.include_router(product_v2_router)
    application.include_router(system_v2_router)

    @application.middleware("http")
    async def attach_trace_id(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        trace_id = _trace_id(request)
        request.state.trace_id = trace_id
        response = await call_next(request)
        response.headers["X-Trace-ID"] = trace_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @application.get("/health", response_model=HealthResponse, tags=["operations"])
    def health(request: Request) -> HealthResponse:
        """Return liveness without depending on PostgreSQL or external services."""
        return HealthResponse(
            status="ok",
            service=cfg.app_name,
            version=API_VERSION,
            trace_id=request.state.trace_id,
        )

    @application.get(
        "/ready",
        response_model=ReadinessResponse,
        responses={503: {"model": ReadinessResponse}},
        tags=["operations"],
    )
    def readiness(request: Request, response: Response) -> ReadinessResponse:
        """Report whether the API can reach its configured database."""
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            logger.warning(
                "database readiness check failed",
                extra={"error_type": type(exc).__name__, "trace_id": request.state.trace_id},
            )
            response.status_code = 503
            return ReadinessResponse(
                status="degraded", database=False, trace_id=request.state.trace_id
            )
        return ReadinessResponse(
            status="ready", database=True, trace_id=request.state.trace_id
        )

    return application


app = create_app()
