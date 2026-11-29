"""Pydantic schemas for Recommendation Agent, Orchestrator, Compare, and Research APIs."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class UserPriorities(BaseModel):
    """User-weighted priorities for deterministic ranking."""

    budget_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    location_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    yield_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    risk_weight: float = Field(default=0.15, ge=0.0, le=1.0)


class RecommendedProperty(BaseModel):
    """Single ranked recommendation with reasons, trade-offs, and evidence."""

    rank: int
    property_id: int
    title: str
    location_name: str
    asking_price_pkr: int
    asking_price_formatted: str
    estimated_value_pkr: int | None = None
    estimated_value_formatted: str | None = None
    net_yield_pct: float | None = None
    score: float
    reasons: list[str] = Field(default_factory=list)
    trade_offs: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class RecommendationAgentOutput(BaseModel):
    """Deterministic shortlist output."""

    shortlist: list[RecommendedProperty] = Field(default_factory=list)
    weights_used: UserPriorities
    methodology_note: str


class OrchestratorStepTrace(BaseModel):
    """Inspectable trace of one agent step."""

    agent_name: str
    status: str
    latency_ms: int
    confidence: str
    warnings: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class ResearchRequest(BaseModel):
    """Request to run a coordinated multi-agent research session."""

    query: str = Field(min_length=2, max_length=1000)
    property_id: int | None = None
    priorities: UserPriorities = Field(default_factory=UserPriorities)
    max_budget_usd: float = Field(default=0.05, ge=0.0, le=1.0)


class ResearchResponse(BaseModel):
    """Verified multi-agent research response."""

    session_id: int | None = None
    trace_id: str
    intent: str
    agents_invoked: list[str]
    status: Literal["ok", "partial", "failed", "insufficient_evidence"]
    summary: str
    confidence: Literal["low", "medium", "high"]
    warnings: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    recommendations: list[RecommendedProperty] = Field(default_factory=list)
    agent_outputs: dict[str, Any] = Field(default_factory=dict)
    steps: list[OrchestratorStepTrace] = Field(default_factory=list)
    verifier_passed: bool = True
    verifier_notes: list[str] = Field(default_factory=list)


class CompareRequest(BaseModel):
    """Compare 2 to 4 properties side-by-side."""

    property_ids: list[int] = Field(min_length=2, max_length=4)


class ComparedPropertyRow(BaseModel):
    """Single column in the comparison workspace."""

    property_id: int
    evidence_id: str
    title: str
    location_name: str
    property_type: str
    area_sqft: float
    original_area_label: str
    asking_price_pkr: int
    asking_price_formatted: str
    price_per_sqft: float
    estimated_value_pkr: int | None = None
    estimated_value_formatted: str | None = None
    asking_vs_estimate_pct: float | None = None
    estimated_net_yield_pct: float | None = None
    risk_status: str = "not_evaluated"
    is_stale: bool = False
    is_synthetic: bool = False
    evidence_ids: list[str] = Field(default_factory=list)


class CompareResponse(BaseModel):
    """Side-by-side comparison result."""

    properties: list[ComparedPropertyRow]
    disclaimers: dict[str, str]
