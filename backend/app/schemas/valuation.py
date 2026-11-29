"""Pydantic schemas for Valuation Agent and valuation endpoints."""

from typing import Literal

from pydantic import BaseModel, Field


class ValuationRequest(BaseModel):
    """Input for estimating fair value of a property or hypothetical specification."""

    property_id: int | None = None
    canonical_code: str | None = None
    property_type: Literal["house", "plot", "apartment"] = "house"
    area_sqft: float = Field(default=2722.5, gt=0)
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: int | None = Field(default=None, ge=0)
    asking_price_pkr: int | None = Field(default=None, ge=0)


class ComparableItem(BaseModel):
    """Comparable property evidence record."""

    property_id: int
    evidence_id: str
    title: str
    location_name: str
    property_type: str
    area_sqft: float
    asking_price_pkr: int
    asking_price_formatted: str
    price_per_sqft: float
    similarity_score: float
    last_updated: str


class FeatureContribution(BaseModel):
    """Local feature attribution explaining valuation estimate."""

    feature: str
    value: str
    impact_pkr: int
    direction: Literal["positive", "negative", "neutral"]


class ValuationAgentOutput(BaseModel):
    """Structured output of the Valuation Agent."""

    property_id: int | None = None
    estimate_pkr: int
    low_pkr: int
    high_pkr: int
    estimate_formatted: str
    low_formatted: str
    high_formatted: str
    asking_price_pkr: int | None = None
    asking_vs_estimate_pct: float | None = None
    range_badge: Literal["above_range", "within_range", "below_range", "no_asking_price"] = (
        "no_asking_price"
    )
    comparables_count: int
    comparables: list[ComparableItem] = Field(default_factory=list)
    top_features: list[FeatureContribution] = Field(default_factory=list)
    data_freshness: str
    coverage_level: Literal["low", "medium", "high"]
    model_version: str
    limitation_note: str
