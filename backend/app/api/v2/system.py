"""FastAPI v2.4.3 System Observability & Hardening router."""

from __future__ import annotations

import time

from fastapi import APIRouter

from app.contracts.responses import StrictResponse
from app.ml.serving import SEPARATE_MODEL_REGISTRIES

router = APIRouter(prefix="/api/v1/system", tags=["System"])

_STARTED_AT = time.monotonic()


class SystemMetricsResponse(StrictResponse):
    service: str
    version: str
    uptime_seconds: float
    slo_availability_target_pct: float
    separate_model_registries: list[str]
    owasp_headers_enabled: bool


@router.get("/metrics", response_model=SystemMetricsResponse)
def get_system_metrics() -> SystemMetricsResponse:
    """Expose sanitized operational metrics for SLO and readiness monitoring."""
    return SystemMetricsResponse(
        service="propagent-ai",
        version="2.4.3",
        uptime_seconds=round(time.monotonic() - _STARTED_AT, 3),
        slo_availability_target_pct=99.5,
        separate_model_registries=list(SEPARATE_MODEL_REGISTRIES),
        owasp_headers_enabled=True,
    )
