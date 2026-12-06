"""Executable HTTP contracts derived from the v2.4.3 OpenAPI baseline."""

from app.contracts.requests import (
    REQUEST_MODEL_BY_OPERATION,
    DocumentUploadInitRequest,
    IngestionTriggerRequest,
    PasswordResetConfirmRequest,
    PasswordResetStartRequest,
    ProfilePatchRequest,
    PropertyCompareRequest,
    RecommendationCriteria,
    RecommendationRequest,
    ReportCreateRequest,
    ScenarioCompareRequest,
)
from app.contracts.responses import (
    RESPONSE_MODEL_BY_OPERATION,
    HealthResponse,
    ReadinessResponse,
)

__all__ = [
    "REQUEST_MODEL_BY_OPERATION",
    "RESPONSE_MODEL_BY_OPERATION",
    "HealthResponse",
    "ReadinessResponse",
    "DocumentUploadInitRequest",
    "IngestionTriggerRequest",
    "PasswordResetConfirmRequest",
    "PasswordResetStartRequest",
    "ProfilePatchRequest",
    "PropertyCompareRequest",
    "RecommendationCriteria",
    "RecommendationRequest",
    "ReportCreateRequest",
    "ScenarioCompareRequest",
]
