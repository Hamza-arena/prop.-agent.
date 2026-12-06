"""Typed Pydantic v2 request contracts explicitly described by the baseline OpenAPI.

These models cover the eight operation-specific request schemas already present
in v2.4.3. The remaining transitional GenericObject request schemas are tracked
as contract gaps; this module does not guess their fields.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PropertyCompareRequest(StrictRequest):
    property_ids: list[UUID] = Field(min_length=2, max_length=5)
    include_valuation: bool = False
    include_investment: bool = False

    @field_validator("property_ids")
    @classmethod
    def require_unique_property_ids(cls, values: list[UUID]) -> list[UUID]:
        if len(values) != len(set(values)):
            raise ValueError("property_ids must contain unique IDs")
        return values


class ProfilePatchRequest(StrictRequest):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    preferred_city_id: UUID | None = None
    buyer_investor_mode: Literal["buyer", "investor", "both"] | None = None


class PasswordResetStartRequest(StrictRequest):
    email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]


class PasswordResetConfirmRequest(StrictRequest):
    token: Annotated[str, StringConstraints(min_length=20)]
    new_password: Annotated[str, StringConstraints(min_length=12)]


class ReportCreateRequest(StrictRequest):
    conversation_id: UUID | None = None
    property_ids: list[UUID] | None = None
    valuation_ids: list[UUID] | None = None
    investment_scenario_ids: list[UUID] | None = None
    saved_search_ids: list[UUID] | None = None
    title: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def require_report_source(self) -> ReportCreateRequest:
        if not any(
            value
            for value in (
                self.conversation_id,
                self.property_ids,
                self.valuation_ids,
                self.investment_scenario_ids,
                self.saved_search_ids,
            )
        ):
            raise ValueError("At least one report source is required")
        return self


class IngestionTriggerRequest(StrictRequest):
    source_ids: list[UUID] = Field(min_length=1)
    mode: Literal["incremental", "full"] | None = None
    dry_run: bool = True
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("source_ids")
    @classmethod
    def require_unique_sources(cls, values: list[UUID]) -> list[UUID]:
        if len(values) != len(set(values)):
            raise ValueError("source_ids must contain unique IDs")
        return values


class ScenarioCompareRequest(StrictRequest):
    scenario_ids: list[UUID] = Field(min_length=2, max_length=10)

    @field_validator("scenario_ids")
    @classmethod
    def require_unique_scenarios(cls, values: list[UUID]) -> list[UUID]:
        if len(values) != len(set(values)):
            raise ValueError("scenario_ids must contain unique IDs")
        return values


class RecommendationCriteria(StrictRequest):
    purpose: Literal["sale", "rent"]
    budget_max_pkr: Decimal | None = Field(default=None, gt=Decimal("0"))
    area_ids: list[UUID] | None = None
    property_types: list[str] | None = None
    weights: dict[str, Annotated[float, Field(ge=0, le=1)]] | None = None


class RecommendationRequest(StrictRequest):
    candidate_property_ids: list[UUID] = Field(min_length=1, max_length=100)
    criteria: RecommendationCriteria


class DocumentUploadInitRequest(StrictRequest):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: Literal["application/pdf", "image/jpeg", "image/png"]
    size_bytes: int = Field(gt=0)
    purpose: Literal["property_information_review"]
    consent: Literal[True]
    consent_notice_version: str = Field(min_length=1)


class TwoFactorEnableRequest(StrictRequest):
    password: Annotated[str, StringConstraints(min_length=1)]


class TwoFactorVerifyRequest(StrictRequest):
    code: Annotated[str, StringConstraints(pattern=r"^\d{6,8}$")]
    purpose: Literal["enrollment", "login", "sensitive_action"] = "enrollment"


class LoginRequest(StrictRequest):
    email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]
    password: str = Field(min_length=1, max_length=1024)


class SignupRequest(StrictRequest):
    email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]
    password: Annotated[str, StringConstraints(min_length=12, max_length=1024)]
    display_name: str = Field(min_length=1, max_length=120)


class PropertySearchFilters(StrictRequest):
    query: str | None = Field(default=None, max_length=300)
    city_ids: list[UUID] | None = None
    area_ids: list[UUID] | None = None
    sub_area_ids: list[UUID] | None = None
    purpose: Literal["sale", "rent"] | None = None
    property_types: list[Literal["house", "plot", "apartment", "commercial", "mixed_use"]] | None = None
    price_min_pkr: Decimal | None = Field(default=None, ge=Decimal("0"))
    price_max_pkr: Decimal | None = Field(default=None, gt=Decimal("0"))
    bedrooms_min: int | None = Field(default=None, ge=0, le=30)
    bedrooms_max: int | None = Field(default=None, ge=0, le=30)
    bathrooms_min: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("30"))
    size_min: Decimal | None = Field(default=None, gt=Decimal("0"))
    size_max: Decimal | None = Field(default=None, gt=Decimal("0"))
    size_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"] | None = None
    status: Literal["active"] = "active"
    sort_by: Literal["relevance", "price_asc", "price_desc", "freshness", "yield"] = "relevance"

    @model_validator(mode="after")
    def validate_ranges(self) -> PropertySearchFilters:
        for lower, upper in (
            (self.price_min_pkr, self.price_max_pkr),
            (self.bedrooms_min, self.bedrooms_max),
            (self.size_min, self.size_max),
        ):
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("minimum filter must not exceed maximum filter")
        return self


class AskPropertyQuestionRequest(StrictRequest):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    stream: bool = True


class SavePropertyRequest(StrictRequest):
    watchlist_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class SavedSearchCreateRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=128)
    filters: PropertySearchFilters


class WatchlistCreateRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=128)


class WatchlistPatchRequest(StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_patch_field(self) -> WatchlistPatchRequest:
        if self.name is None:
            raise ValueError("at least one editable field is required")
        return self


class WatchlistItemCreateRequest(StrictRequest):
    property_id: UUID
    notes: str | None = Field(default=None, max_length=2000)


class NotificationPreferencesPatchRequest(StrictRequest):
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    price_change_alerts: bool | None = None
    research_updates: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> NotificationPreferencesPatchRequest:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("at least one notification preference is required")
        return self


class NotificationPatchRequest(StrictRequest):
    is_read: bool


class ConversationCreateRequest(StrictRequest):
    title: str | None = Field(default=None, max_length=200)
    memory_enabled: bool = True


class ConversationPatchRequest(StrictRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    memory_enabled: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> ConversationPatchRequest:
        if self.title is None and self.memory_enabled is None:
            raise ValueError("at least one editable field is required")
        return self


class ChatMessageCreateRequest(StrictRequest):
    content: str = Field(min_length=1, max_length=12000)
    client_message_id: UUID | None = None


class ConversationReportRequest(StrictRequest):
    title: str | None = Field(default=None, max_length=200)
    include_citations: bool = True


class MemoryCreateRequest(StrictRequest):
    content: str = Field(min_length=1, max_length=2000)
    memory_type: Literal["preference", "goal", "constraint", "context"]
    conversation_id: UUID | None = None


class MemoryPatchRequest(StrictRequest):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    enabled: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> MemoryPatchRequest:
        if self.content is None and self.enabled is None:
            raise ValueError("at least one editable field is required")
        return self


class ChatFeedbackRequest(StrictRequest):
    rating: Literal[-1, 0, 1]
    comment: str | None = Field(default=None, max_length=4000)


class TaskCancelRequest(StrictRequest):
    reason: str | None = Field(default=None, max_length=500)


class UserPreferencesPatchRequest(StrictRequest):
    preferred_city_id: UUID | None = None
    currency: Literal["PKR"] | None = None
    area_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"] | None = None
    language: Literal["en"] | None = None
    buyer_investor_mode: Literal["buyer", "investor", "both"] | None = None
    memory_global_enabled: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> UserPreferencesPatchRequest:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("at least one preference is required")
        return self


class ValuationCompareRequest(StrictRequest):
    property_ids: list[UUID] = Field(min_length=2, max_length=5)

    @field_validator("property_ids")
    @classmethod
    def require_unique_ids(cls, values: list[UUID]) -> list[UUID]:
        if len(values) != len(set(values)):
            raise ValueError("property_ids must contain unique IDs")
        return values


class PropertyValuationRequest(StrictRequest):
    property_id: UUID | None = None
    listing_id: UUID | None = None
    city_id: UUID | None = None
    area_id: UUID | None = None
    property_type: Literal["house", "plot", "apartment", "commercial", "mixed_use"] | None = None
    area_value: Decimal | None = Field(default=None, gt=Decimal("0"))
    area_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"] | None = None
    bedrooms: int | None = Field(default=None, ge=0, le=30)
    bathrooms: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("30"))

    @model_validator(mode="after")
    def require_property_or_features(self) -> PropertyValuationRequest:
        if self.property_id is None and not all(
            (self.city_id, self.area_id, self.property_type, self.area_value, self.area_unit)
        ):
            raise ValueError("provide property_id or complete location/type/area features")
        return self


class YieldPredictRequest(StrictRequest):
    property_id: UUID | None = None
    asking_price_pkr: Decimal | None = Field(default=None, gt=Decimal("0"))
    monthly_rent_pkr: Decimal | None = Field(default=None, ge=Decimal("0"))
    vacancy_rate_pct: Decimal = Field(default=Decimal("8.33"), ge=Decimal("0"), le=Decimal("100"))

    @model_validator(mode="after")
    def require_property_or_money_inputs(self) -> YieldPredictRequest:
        if self.property_id is None and (self.asking_price_pkr is None or self.monthly_rent_pkr is None):
            raise ValueError("provide property_id or both asking_price_pkr and monthly_rent_pkr")
        return self


class InvestmentAssumptions(StrictRequest):
    purchase_price_pkr: Decimal = Field(gt=Decimal("0"))
    monthly_rent_pkr: Decimal | None = Field(default=None, ge=Decimal("0"))
    transaction_cost_pct: Decimal = Field(default=Decimal("8.0"), ge=Decimal("0"), le=Decimal("50"))
    renovation_cost_pkr: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    annual_maintenance_pkr: Decimal = Field(default=Decimal("120000"), ge=Decimal("0"))
    annual_property_tax_pkr: Decimal = Field(default=Decimal("30000"), ge=Decimal("0"))
    vacancy_rate_pct: Decimal = Field(default=Decimal("8.33"), ge=Decimal("0"), le=Decimal("100"))
    use_financing: bool = False
    down_payment_pct: Decimal = Field(default=Decimal("30"), ge=Decimal("0"), le=Decimal("100"))
    loan_amount_pkr: Decimal | None = Field(default=None, ge=Decimal("0"))
    annual_interest_rate_pct: Decimal = Field(default=Decimal("18"), ge=Decimal("0"), le=Decimal("60"))
    loan_tenure_years: int = Field(default=15, ge=1, le=35)
    annual_appreciation_pct: Decimal = Field(default=Decimal("8"), ge=Decimal("-20"), le=Decimal("50"))
    annual_rent_growth_pct: Decimal = Field(default=Decimal("6"), ge=Decimal("-20"), le=Decimal("50"))


class InvestmentCalculateRequest(InvestmentAssumptions):
    property_id: UUID | None = None


class InvestmentScenarioCreateRequest(StrictRequest):
    property_id: UUID
    scenario_name: str = Field(min_length=1, max_length=128)
    assumptions: InvestmentAssumptions


class DocumentFieldCorrectionRequest(StrictRequest):
    corrected_value: str = Field(min_length=1, max_length=2000)
    reason: str = Field(min_length=5, max_length=1000)


class DocumentFieldReviewRequest(StrictRequest):
    decision: Literal["accept", "reject", "needs_review"]
    note: str | None = Field(default=None, max_length=1000)


class RiskDocumentAnalysisRequest(StrictRequest):
    document_id: UUID


class DataSourceCreateRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=128)
    source_type: Literal["manual", "licensed_api", "licensed_dataset", "public_dataset"]
    license_reference: str = Field(min_length=1, max_length=512)
    permitted_use: str = Field(min_length=1, max_length=2000)
    refresh_policy: str = Field(min_length=1, max_length=500)


class DataSourcePatchRequest(StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    license_reference: str | None = Field(default=None, max_length=512)
    permitted_use: str | None = Field(default=None, max_length=2000)
    refresh_policy: str | None = Field(default=None, max_length=500)
    active: bool | None = None

    @model_validator(mode="after")
    def require_patch_field(self) -> DataSourcePatchRequest:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("at least one data-source field is required")
        return self


class ReviewQueueResolveRequest(StrictRequest):
    disposition: Literal["resolved", "rejected", "needs_follow_up"]
    resolution_note: str = Field(min_length=5, max_length=2000)


class ModelReleaseRequest(StrictRequest):
    reason: str = Field(min_length=10, max_length=1000)
    confirm: Literal[True]


class EvaluationCreateRequest(StrictRequest):
    suite_name: str = Field(min_length=1, max_length=128)
    dataset_version: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)


class EvaluationRunRequest(StrictRequest):
    reason: str = Field(min_length=5, max_length=500)
    sample_limit: int = Field(default=1000, ge=1, le=10000)


class PromptCreateRequest(StrictRequest):
    prompt_key: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=20000)
    change_reason: str = Field(min_length=5, max_length=1000)


RequestModel = type[StrictRequest]
REQUEST_MODEL_BY_OPERATION: dict[str, RequestModel] = {
    "post_auth_2fa_enable": TwoFactorEnableRequest,
    "post_auth_2fa_verify": TwoFactorVerifyRequest,
    "post_auth_login": LoginRequest,
    "post_auth_password_reset": PasswordResetStartRequest,
    "post_auth_password_reset_confirm": PasswordResetConfirmRequest,
    "post_auth_signup": SignupRequest,
    "patch_users_me": ProfilePatchRequest,
    "post_properties_compare": PropertyCompareRequest,
    "post_properties_by_id_ask_ai": AskPropertyQuestionRequest,
    "post_properties_by_id_save": SavePropertyRequest,
    "post_saved_searches": SavedSearchCreateRequest,
    "post_watchlists": WatchlistCreateRequest,
    "patch_watchlists_by_id": WatchlistPatchRequest,
    "post_watchlists_by_id_items": WatchlistItemCreateRequest,
    "post_notifications_preferences": NotificationPreferencesPatchRequest,
    "patch_notifications_by_id": NotificationPatchRequest,
    "post_chat_conversations": ConversationCreateRequest,
    "patch_chat_conversations_by_id": ConversationPatchRequest,
    "post_chat_conversations_by_id_messages": ChatMessageCreateRequest,
    "post_chat_conversations_by_id_report": ConversationReportRequest,
    "post_chat_memory": MemoryCreateRequest,
    "patch_chat_memory_by_id": MemoryPatchRequest,
    "post_chat_messages_by_id_feedback": ChatFeedbackRequest,
    "post_chat_tasks_by_task_id_cancel": TaskCancelRequest,
    "patch_user_preferences": UserPreferencesPatchRequest,
    "post_valuation_compare": ValuationCompareRequest,
    "post_valuation_rent_predict": PropertyValuationRequest,
    "post_valuation_sale_predict": PropertyValuationRequest,
    "post_valuation_transaction_predict": PropertyValuationRequest,
    "post_valuation_yield_predict": YieldPredictRequest,
    "post_investment_calculate": InvestmentCalculateRequest,
    "post_investment_scenarios": InvestmentScenarioCreateRequest,
    "post_documents_by_id_fields_by_field_correct": DocumentFieldCorrectionRequest,
    "patch_documents_by_id_fields_by_field_review": DocumentFieldReviewRequest,
    "post_risk_document": RiskDocumentAnalysisRequest,
    "post_admin_data_sources": DataSourceCreateRequest,
    "patch_admin_data_sources_by_id": DataSourcePatchRequest,
    "post_admin_review_queue_by_id_resolve": ReviewQueueResolveRequest,
    "post_admin_models_by_model_version_id_promote": ModelReleaseRequest,
    "post_admin_models_by_model_version_id_rollback": ModelReleaseRequest,
    "post_operator_evaluations": EvaluationCreateRequest,
    "post_operator_evaluations_by_id_run": EvaluationRunRequest,
    "post_operator_prompts": PromptCreateRequest,
    "post_reports": ReportCreateRequest,
    "post_admin_ingestion_jobs": IngestionTriggerRequest,
    "post_investment_scenarios_compare": ScenarioCompareRequest,
    "post_recommendations": RecommendationRequest,
    "post_risk_documents": DocumentUploadInitRequest,
}
