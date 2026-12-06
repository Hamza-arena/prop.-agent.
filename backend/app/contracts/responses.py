"""Operation-specific response models for the v2.4.3 OpenAPI contract."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal, TypeAlias
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

JsonObject: TypeAlias = dict[str, JsonValue]


class StrictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class HealthResponse(StrictResponse):
    status: Literal["ok"]
    service: str
    version: str
    trace_id: str


class ReadinessResponse(StrictResponse):
    status: Literal["ready", "degraded"]
    database: bool
    trace_id: str


class PageResponse(StrictResponse):
    next_cursor: str | None = None
    total: int | None = Field(default=None, ge=0)
    trace_id: str | None = None


class FieldErrorResponse(StrictResponse):
    field: str
    code: str
    message: str


class ProblemResponse(StrictResponse):
    type: str = "about:blank"
    title: str
    status: int = Field(ge=400, le=599)
    code: str
    detail: str | None = None
    field_errors: list[FieldErrorResponse] = Field(default_factory=list)
    trace_id: str


class OperationStatusResponse(StrictResponse):
    status: Literal["ok", "accepted", "pending", "completed"]
    message: str | None = None
    trace_id: str | None = None


class PublicUserResponse(StrictResponse):
    id: UUID
    email: str
    display_name: str
    role: str
    status: str


class AuthSessionResponse(StrictResponse):
    user: PublicUserResponse
    session_expires_at: datetime
    permissions_version: int = Field(ge=0)
    trace_id: str | None = None


class MfaEnrollmentResponse(StrictResponse):
    enrollment_id: UUID
    secret: str
    otpauth_uri: str
    expires_at: datetime


class MfaStatusResponse(StrictResponse):
    enabled: bool
    recovery_codes: list[str] = Field(default_factory=list)


class AuthenticatedPrincipalResponse(StrictResponse):
    user: PublicUserResponse
    permissions_version: int = Field(ge=0)
    mfa_enabled: bool


class SignupResponse(StrictResponse):
    user_id: UUID
    status: Literal["verification_pending", "active"]
    verification_required: bool
    trace_id: str | None = None


class UserProfileResponse(StrictResponse):
    id: UUID
    email: str
    display_name: str
    preferred_city_id: UUID | None = None
    buyer_investor_mode: Literal["buyer", "investor", "both"]
    status: str


class ListingResponse(StrictResponse):
    id: UUID
    property_id: UUID | None = None
    source_id: UUID
    title: str
    asking_price_pkr: Decimal = Field(gt=Decimal("0"))
    currency: Literal["PKR"]
    status: str
    source_url: str | None = None
    fetched_at: datetime
    updated_at: datetime
    freshness_status: Literal["fresh", "current", "stale", "old", "unknown"]


class ListingListResponse(PageResponse):
    items: list[ListingResponse]


class PropertySummaryResponse(StrictResponse):
    id: UUID
    title: str
    city_id: UUID
    area_id: UUID | None = None
    sub_area_id: UUID | None = None
    property_type: str
    purpose: Literal["sale", "rent"]
    asking_price_pkr: Decimal = Field(gt=Decimal("0"))
    currency: Literal["PKR"] = "PKR"
    area_value: Decimal = Field(gt=Decimal("0"))
    area_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"]
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: Decimal | None = Field(default=None, ge=Decimal("0"))
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    freshness_status: Literal["fresh", "current", "stale", "old", "unknown"]


class PropertyDetailResponse(PropertySummaryResponse):
    description: str
    normalized_address: str | None = None
    features: list[str] = Field(default_factory=list)
    listing_count: int = Field(ge=0)


class PropertySearchResponse(PageResponse):
    items: list[PropertySummaryResponse]
    filters_applied: JsonObject


class MapSearchResponse(PageResponse):
    items: list[PropertySummaryResponse]
    bounds: list[Decimal] = Field(min_length=4, max_length=4)


class PropertyComparisonItemResponse(StrictResponse):
    property: PropertySummaryResponse
    valuation_id: UUID | None = None
    estimated_price_pkr: Decimal | None = Field(default=None, gt=Decimal("0"))
    monthly_rent_pkr: Decimal | None = Field(default=None, ge=Decimal("0"))
    gross_yield_pct: Decimal | None = None
    comparison_notes: list[str] = Field(default_factory=list)


class PropertyComparisonResponse(StrictResponse):
    items: list[PropertyComparisonItemResponse] = Field(min_length=2, max_length=5)
    limitations: list[str] = Field(default_factory=list)
    trace_id: str


class CitationResponse(StrictResponse):
    source_id: UUID
    label: str
    url: str | None = None
    observed_at: datetime | None = None


class ResearchAnswerResponse(StrictResponse):
    answer: str
    citations: list[CitationResponse] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    trace_id: str


class AcceptedTaskResponse(StrictResponse):
    task_id: UUID
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    events_url: str
    trace_id: str


class SavedPropertyResponse(StrictResponse):
    id: UUID
    property_id: UUID
    watchlist_id: UUID | None = None
    created_at: datetime


class SavedSearchResponse(StrictResponse):
    id: UUID
    name: str
    filters: JsonObject
    is_active: bool
    created_at: datetime


class SavedSearchListResponse(PageResponse):
    items: list[SavedSearchResponse]


class WatchlistResponse(StrictResponse):
    id: UUID
    name: str
    item_count: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime


class WatchlistDetailResponse(WatchlistResponse):
    items: list[SavedPropertyResponse]
    next_cursor: str | None = None


class WatchlistListResponse(PageResponse):
    items: list[WatchlistResponse]


class NotificationResponse(StrictResponse):
    id: UUID
    event_type: str
    message: str
    is_read: bool
    created_at: datetime


class NotificationListResponse(PageResponse):
    items: list[NotificationResponse]


class NotificationPreferencesResponse(StrictResponse):
    in_app_enabled: bool
    email_enabled: bool
    price_change_alerts: bool
    research_updates: bool


class ConversationResponse(StrictResponse):
    id: UUID
    title: str | None = None
    memory_enabled: bool
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(PageResponse):
    items: list[ConversationResponse]


class MessageResponse(StrictResponse):
    id: UUID
    conversation_id: UUID
    role: Literal["user", "assistant", "system"]
    content: str
    structured_payload: JsonObject | None = None
    created_at: datetime


class MessageListResponse(PageResponse):
    items: list[MessageResponse]


class MemoryResponse(StrictResponse):
    id: UUID
    conversation_id: UUID | None = None
    content: str
    memory_type: Literal["preference", "goal", "constraint", "context"]
    enabled: bool
    created_at: datetime


class MemoryListResponse(PageResponse):
    items: list[MemoryResponse]


class FeedbackResponse(StrictResponse):
    id: UUID
    message_id: UUID
    rating: Literal[-1, 0, 1]
    created_at: datetime


class TaskStatusResponse(StrictResponse):
    task_id: UUID
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    cancellation_requested: bool
    trace_id: str


class UserPreferencesResponse(StrictResponse):
    preferred_city_id: UUID | None = None
    currency: Literal["PKR"] = "PKR"
    area_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"]
    language: Literal["en"] = "en"
    buyer_investor_mode: Literal["buyer", "investor", "both"]
    memory_global_enabled: bool


class ValuationResponse(StrictResponse):
    id: UUID
    property_id: UUID
    listing_id: UUID | None = None
    model_version_id: UUID
    estimated_asking_price_pkr: Decimal = Field(gt=Decimal("0"))
    lower_bound_pkr: Decimal = Field(gt=Decimal("0"))
    upper_bound_pkr: Decimal = Field(gt=Decimal("0"))
    confidence: Literal["low", "medium", "high"]
    observed_at: datetime
    limitations: list[str]


class ValuationCompareResponse(StrictResponse):
    items: list[ValuationResponse] = Field(min_length=2, max_length=5)
    trace_id: str


class RentEstimateResponse(StrictResponse):
    property_id: UUID | None = None
    estimated_monthly_rent_pkr: Decimal = Field(ge=Decimal("0"))
    lower_bound_pkr: Decimal = Field(ge=Decimal("0"))
    upper_bound_pkr: Decimal = Field(ge=Decimal("0"))
    confidence: Literal["low", "medium", "high"]
    model_version_id: UUID
    limitations: list[str]


class YieldEstimateResponse(StrictResponse):
    property_id: UUID | None = None
    asking_price_pkr: Decimal = Field(gt=Decimal("0"))
    monthly_rent_pkr: Decimal = Field(ge=Decimal("0"))
    gross_yield_pct: Decimal
    net_yield_pct: Decimal | None = None
    assumptions: JsonObject
    limitations: list[str]


class ModelVersionResponse(StrictResponse):
    id: UUID
    model_name: str
    version: str
    status: str
    approved_at: datetime | None = None
    public_safe_metadata: JsonObject


class ModelVersionListResponse(PageResponse):
    items: list[ModelVersionResponse]


class PublicModelVersionResponse(StrictResponse):
    model_name: str
    version: str
    status: Literal["approved", "active", "retired"]
    evaluation_summary: str
    limitations: list[str]


class PublicModelVersionListResponse(PageResponse):
    items: list[PublicModelVersionResponse]


class InvestmentAnalysisResponse(StrictResponse):
    id: UUID | None = None
    property_id: UUID | None = None
    purchase_price_pkr: Decimal = Field(gt=Decimal("0"))
    estimated_monthly_rent_pkr: Decimal = Field(ge=Decimal("0"))
    total_investment_pkr: Decimal = Field(ge=Decimal("0"))
    gross_yield_pct: Decimal
    net_yield_pct: Decimal
    monthly_cash_flow_pkr: Decimal
    cash_on_cash_roi_pct: Decimal
    assumptions: JsonObject
    limitations: list[str]
    trace_id: str | None = None


class InvestmentScenarioResponse(StrictResponse):
    id: UUID
    property_id: UUID
    scenario_name: str
    input_assumptions: JsonObject
    output_metrics: InvestmentAnalysisResponse
    created_at: datetime


class InvestmentScenarioListResponse(PageResponse):
    items: list[InvestmentScenarioResponse]


class InvestmentScenarioComparisonResponse(StrictResponse):
    scenarios: list[InvestmentScenarioResponse] = Field(min_length=2, max_length=10)
    comparison_notes: list[str]


class RecommendationItemResponse(StrictResponse):
    property: PropertySummaryResponse
    rank: int = Field(ge=1)
    score: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    explanation: list[str]


class RecommendationResponse(StrictResponse):
    items: list[RecommendationItemResponse]
    applied_hard_filters: JsonObject
    unresolved_constraints: list[str] = Field(default_factory=list)
    trace_id: str


class DeletionStatusResponse(StrictResponse):
    job_id: UUID
    status: Literal["queued", "running", "completed", "failed"]
    requested_at: datetime
    estimated_purge_at: datetime | None = None
    backup_purge_status: Literal["unknown", "pending", "complete", "failed"]


class DocumentCorrectionResponse(StrictResponse):
    document_id: UUID
    field_name: str
    corrected_value: str
    corrected_at: datetime


class DocumentFieldReviewResponse(StrictResponse):
    document_id: UUID
    field_name: str
    review_status: Literal["accepted", "rejected", "needs_review"]
    reviewed_at: datetime


class DocumentReviewFieldResponse(StrictResponse):
    field_name: str
    field_value_redacted: str
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    review_status: Literal["unreviewed", "accepted", "rejected", "needs_review"]


class DocumentReviewViewResponse(StrictResponse):
    document_id: UUID
    status: str
    fields: list[DocumentReviewFieldResponse]
    limitations: list[str]


class RiskFindingResponse(StrictResponse):
    id: UUID
    finding_type: str
    severity: Literal["low", "medium", "high", "critical"]
    score: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    explanation: str
    status: Literal["needs_review", "reviewed", "dismissed"]
    created_at: datetime


class RiskFindingsResponse(StrictResponse):
    findings: list[RiskFindingResponse]
    limitations: list[str]


class DocumentUploadInitResponse(StrictResponse):
    document_id: UUID
    upload_url: str
    upload_expires_at: datetime
    required_headers: dict[str, str]


class DocumentProcessingStatusResponse(StrictResponse):
    document_id: UUID
    status: Literal["uploaded", "queued", "processing", "complete", "failed"]
    processing_job_id: UUID | None = None
    updated_at: datetime


class ReviewQueueItemResponse(StrictResponse):
    id: UUID
    resource_type: str
    resource_id: UUID
    status: Literal["open", "assigned", "resolved", "rejected", "needs_follow_up"]
    assigned_to: UUID | None = None
    resolution_note: str | None = None
    created_at: datetime


class ReviewQueueResponse(PageResponse):
    items: list[ReviewQueueItemResponse]


class ReportSectionResponse(StrictResponse):
    title: str
    content: str
    citations: list[CitationResponse] = Field(default_factory=list)


class ReportResponse(StrictResponse):
    id: UUID
    title: str
    status: Literal["queued", "running", "complete", "failed"]
    sections: list[ReportSectionResponse]
    generated_at: datetime | None = None
    limitations: list[str]


class ReportListResponse(PageResponse):
    items: list[ReportResponse]


class ReportVersionResponse(StrictResponse):
    id: UUID
    report_id: UUID
    version: int = Field(ge=1)
    created_at: datetime


class ReportVersionListResponse(PageResponse):
    items: list[ReportVersionResponse]


class AgentTaskTraceResponse(StrictResponse):
    id: UUID
    agent_name: str
    status: str
    error_code: str | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    created_at: datetime


class AgentRunResponse(StrictResponse):
    id: UUID
    trace_id: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    tasks: list[AgentTaskTraceResponse]


class AgentRunListResponse(PageResponse):
    items: list[AgentRunResponse]


class AuditLogResponse(StrictResponse):
    id: UUID
    actor_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    timestamp: datetime
    metadata: JsonObject


class AuditLogListResponse(PageResponse):
    items: list[AuditLogResponse]


class DataSourceResponse(StrictResponse):
    id: UUID
    name: str
    source_type: str
    license_reference: str
    permitted_use: str
    refresh_policy: str
    active: bool
    reliability_status: Literal["unrated", "provisional", "established", "degraded"]
    last_successful_ingest_at: datetime | None = None


class DataSourceListResponse(PageResponse):
    items: list[DataSourceResponse]


class DataRunResponse(StrictResponse):
    id: UUID
    source_id: UUID | None = None
    run_type: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    summary: JsonObject | None = None
    error_code: str | None = None


class DataRunListResponse(PageResponse):
    items: list[DataRunResponse]


class DataQualitySourceResponse(StrictResponse):
    source_id: UUID
    reliability_status: Literal["unrated", "provisional", "established", "degraded"]
    sample_size: int = Field(ge=0)
    coverage_pct: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    missing_components: list[str]


class DataQualityResponse(StrictResponse):
    sources: list[DataQualitySourceResponse]
    evaluated_at: datetime


class IngestionJobResponse(StrictResponse):
    id: UUID
    source_id: UUID
    status: str
    total_records: int = Field(ge=0)
    accepted_records: int = Field(ge=0)
    flagged_records: int = Field(ge=0)
    rejected_records: int = Field(ge=0)
    created_at: datetime
    completed_at: datetime | None = None


class IngestionJobListResponse(PageResponse):
    items: list[IngestionJobResponse]


class AdminMetricsResponse(StrictResponse):
    users_total: int = Field(ge=0)
    properties_total: int = Field(ge=0)
    active_listings: int = Field(ge=0)
    open_review_items: int = Field(ge=0)
    pending_ingestion_jobs: int = Field(ge=0)
    measured_at: datetime


class ModelReleaseResponse(StrictResponse):
    model_version: ModelVersionResponse
    action: Literal["promoted", "rolled_back"]
    actor_id: UUID
    reason: str
    performed_at: datetime


class EvaluationResponse(StrictResponse):
    id: UUID
    suite_name: str
    dataset_version: str
    status: str
    created_at: datetime


class EvaluationListResponse(PageResponse):
    items: list[EvaluationResponse]


class EvaluationRunResponse(StrictResponse):
    evaluation_id: UUID
    run_id: UUID
    status: Literal["queued", "running", "complete", "failed"]
    metrics: JsonObject | None = None
    started_at: datetime
    completed_at: datetime | None = None


class PromptResponse(StrictResponse):
    id: UUID
    prompt_key: str
    version: str
    status: Literal["draft", "approved", "retired"]
    change_reason: str
    created_at: datetime


class PromptListResponse(PageResponse):
    items: list[PromptResponse]


ResponseModel = type[StrictResponse]
RESPONSE_MODEL_BY_OPERATION: dict[str, ResponseModel] = {
    "post_auth_2fa_enable": MfaEnrollmentResponse,
    "post_auth_2fa_verify": MfaStatusResponse,
    "post_auth_login": AuthSessionResponse,
    "post_auth_logout": OperationStatusResponse,
    "get_auth_me": AuthenticatedPrincipalResponse,
    "post_auth_password_reset": OperationStatusResponse,
    "post_auth_password_reset_confirm": OperationStatusResponse,
    "post_auth_refresh": AuthSessionResponse,
    "post_auth_signup": SignupResponse,
    "get_users_me": UserProfileResponse,
    "patch_users_me": UserProfileResponse,
    "get_listings_by_listing_id": ListingResponse,
    "get_properties": PropertySearchResponse,
    "post_properties_compare": PropertyComparisonResponse,
    "get_properties_search_map": MapSearchResponse,
    "get_properties_by_id": PropertyDetailResponse,
    "post_properties_by_id_ask_ai": AcceptedTaskResponse,
    "get_properties_by_id_investment": InvestmentAnalysisResponse,
    "get_properties_by_id_listings": ListingListResponse,
    "get_properties_by_id_risk": RiskFindingsResponse,
    "post_properties_by_id_save": SavedPropertyResponse,
    "get_properties_by_id_valuation": ValuationResponse,
    "get_saved_searches": SavedSearchListResponse,
    "post_saved_searches": SavedSearchResponse,
    "get_watchlists": WatchlistListResponse,
    "post_watchlists": WatchlistResponse,
    "get_watchlists_by_id": WatchlistDetailResponse,
    "patch_watchlists_by_id": WatchlistResponse,
    "post_watchlists_by_id_items": SavedPropertyResponse,
    "get_notifications": NotificationListResponse,
    "post_notifications_preferences": NotificationPreferencesResponse,
    "patch_notifications_by_id": NotificationResponse,
    "get_chat_conversations": ConversationListResponse,
    "post_chat_conversations": ConversationResponse,
    "patch_chat_conversations_by_id": ConversationResponse,
    "get_chat_conversations_by_id_messages": MessageListResponse,
    "post_chat_conversations_by_id_messages": AcceptedTaskResponse,
    "post_chat_conversations_by_id_refresh_context": OperationStatusResponse,
    "post_chat_conversations_by_id_report": AcceptedTaskResponse,
    "get_chat_memory": MemoryListResponse,
    "post_chat_memory": MemoryResponse,
    "get_chat_memory_by_id": MemoryResponse,
    "patch_chat_memory_by_id": MemoryResponse,
    "post_chat_messages_by_id_feedback": FeedbackResponse,
    "post_chat_tasks_by_task_id_cancel": TaskStatusResponse,
    "get_user_preferences": UserPreferencesResponse,
    "patch_user_preferences": UserPreferencesResponse,
    "post_valuation_compare": ValuationCompareResponse,
    "get_valuation_models": ModelVersionListResponse,
    "get_valuation_models_by_name_public_versions": PublicModelVersionListResponse,
    "get_valuation_models_by_name_versions": ModelVersionListResponse,
    "post_valuation_rent_predict": RentEstimateResponse,
    "post_valuation_sale_predict": ValuationResponse,
    "post_valuation_transaction_predict": ValuationResponse,
    "post_valuation_yield_predict": YieldEstimateResponse,
    "get_valuations_by_valuation_id": ValuationResponse,
    "post_investment_calculate": InvestmentAnalysisResponse,
    "get_investment_report_by_id": InvestmentAnalysisResponse,
    "get_investment_scenarios": InvestmentScenarioListResponse,
    "post_investment_scenarios": InvestmentScenarioResponse,
    "post_investment_scenarios_compare": InvestmentScenarioComparisonResponse,
    "get_investment_scenarios_by_id": InvestmentScenarioResponse,
    "post_recommendations": RecommendationResponse,
    "get_documents_by_id_deletion_status": DeletionStatusResponse,
    "post_documents_by_id_fields_by_field_correct": DocumentCorrectionResponse,
    "patch_documents_by_id_fields_by_field_review": DocumentFieldReviewResponse,
    "get_documents_by_id_review_view": DocumentReviewViewResponse,
    "post_risk_document": AcceptedTaskResponse,
    "get_risk_document_by_job": AcceptedTaskResponse,
    "post_risk_documents": DocumentUploadInitResponse,
    "get_risk_documents_by_id_findings": RiskFindingsResponse,
    "get_risk_documents_by_id_status": DocumentProcessingStatusResponse,
    "post_risk_listing_by_id": AcceptedTaskResponse,
    "get_risk_review_queue": ReviewQueueResponse,
    "get_reports": ReportListResponse,
    "post_reports": AcceptedTaskResponse,
    "get_reports_by_id": ReportResponse,
    "get_reports_by_id_versions": ReportVersionListResponse,
    "get_admin_agent_runs": AgentRunListResponse,
    "get_admin_audit_log": AuditLogListResponse,
    "get_admin_data_quality": DataQualityResponse,
    "get_admin_data_runs": DataRunListResponse,
    "get_admin_data_sources": DataSourceListResponse,
    "post_admin_data_sources": DataSourceResponse,
    "patch_admin_data_sources_by_id": DataSourceResponse,
    "get_admin_ingestion_jobs": IngestionJobListResponse,
    "post_admin_ingestion_jobs": AcceptedTaskResponse,
    "get_admin_ingestion_jobs_by_id": IngestionJobResponse,
    "get_admin_metrics": AdminMetricsResponse,
    "get_admin_review_queue": ReviewQueueResponse,
    "post_admin_review_queue_by_id_resolve": ReviewQueueItemResponse,
    "get_admin_models": ModelVersionListResponse,
    "post_admin_models_by_model_version_id_promote": ModelReleaseResponse,
    "post_admin_models_by_model_version_id_rollback": ModelReleaseResponse,
    "get_operator_evaluations": EvaluationListResponse,
    "post_operator_evaluations": EvaluationResponse,
    "post_operator_evaluations_by_id_run": EvaluationRunResponse,
    "get_operator_prompts": PromptListResponse,
    "post_operator_prompts": PromptResponse,
}
