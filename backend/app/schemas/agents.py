"""Strict Pydantic contracts for all specialized agents."""

from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

AgentStatus = Literal["ok", "partial", "failed", "insufficient_evidence"]
ConfidenceLevel = Literal["low", "medium", "high"]


class AgentResult(BaseModel, Generic[T]):
    """Standard envelope returned by every specialized agent."""

    status: AgentStatus
    result: T | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "medium"
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    model_version: str = "deterministic-v1"
    latency_ms: int = Field(default=0, ge=0)
    trace_id: str = ""


class SearchFilters(BaseModel):
    """Structured property search filters."""

    canonical_code: str | None = None
    location_text: str | None = None
    property_type: Literal["house", "plot", "apartment"] | None = None
    purpose: Literal["sale", "rent"] = "sale"
    min_price_pkr: int | None = Field(default=None, ge=0)
    max_price_pkr: int | None = Field(default=None, ge=0)
    min_area_sqft: float | None = Field(default=None, ge=0)
    max_area_sqft: float | None = Field(default=None, ge=0)
    min_bedrooms: int | None = Field(default=None, ge=0)
    include_non_canonical: bool = False


class SearchResultItem(BaseModel):
    """Single property search hit with match explanation."""

    property_id: int
    evidence_id: str
    title: str
    property_type: str
    purpose: str
    price_pkr: int
    price_formatted: str
    area_sqft: float
    original_area_value: float
    original_area_unit: str
    bedrooms: int | None = None
    bathrooms: int | None = None
    location_name: str
    canonical_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    relevance_score: float
    matched_filters: list[str] = Field(default_factory=list)
    unmatched_filters: list[str] = Field(default_factory=list)
    match_explanation: str
    is_synthetic: bool = False
    is_stale: bool = False
    is_outlier: bool = False
    last_updated: str


class RelaxedFilterSuggestion(BaseModel):
    """Suggested filter relaxation when zero results are found."""

    description: str
    filters: SearchFilters


class SearchAgentOutput(BaseModel):
    """Structured output of the Search Agent."""

    query: str
    parsed_filters: SearchFilters
    total_matches: int
    items: list[SearchResultItem] = Field(default_factory=list)
    relaxed_suggestions: list[RelaxedFilterSuggestion] = Field(default_factory=list)
    used_llm_parser: bool = False
