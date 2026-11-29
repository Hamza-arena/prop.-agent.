"""Search and property detail endpoints."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.search import SearchAgent
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.data_pipeline.freshness import is_stale
from app.data_pipeline.normalizers import format_pkr
from app.db.models.geo import Location
from app.db.models.listings import ListingSnapshot, Property
from app.db.session import get_db
from app.schemas.agents import AgentResult, SearchAgentOutput, SearchFilters

router = APIRouter()


class SearchRequest(BaseModel):
    """POST /api/v1/search request body."""

    query: str = ""
    filters: SearchFilters | None = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    sort_by: Literal["relevance", "price_asc", "price_desc", "newest"] = "relevance"


@router.post("/search", response_model=AgentResult[SearchAgentOutput])
def search_properties_post(
    payload: SearchRequest,
    db: Session = Depends(get_db),
) -> AgentResult[SearchAgentOutput]:
    """Hybrid property search with NL parsing (English, Urdu, Roman Urdu) + filters."""
    agent = SearchAgent()
    return agent.run(
        db,
        query=payload.query,
        explicit_filters=payload.filters,
        limit=payload.limit,
        offset=payload.offset,
        sort_by=payload.sort_by,
        trace_id=get_trace_id(),
    )


@router.get("/search", response_model=AgentResult[SearchAgentOutput])
def search_properties_get(
    q: str = Query(default="", description="Natural language query"),
    property_type: Literal["house", "plot", "apartment"] | None = None,
    purpose: Literal["sale", "rent"] = "sale",
    max_price_pkr: int | None = None,
    min_price_pkr: int | None = None,
    canonical_code: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["relevance", "price_asc", "price_desc", "newest"] = "relevance",
    db: Session = Depends(get_db),
) -> AgentResult[SearchAgentOutput]:
    """GET variant for property search."""
    filters = SearchFilters(
        property_type=property_type,
        purpose=purpose,
        max_price_pkr=max_price_pkr,
        min_price_pkr=min_price_pkr,
        canonical_code=canonical_code,
    )
    agent = SearchAgent()
    return agent.run(
        db,
        query=q,
        explicit_filters=filters,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        trace_id=get_trace_id(),
    )


@router.get("/properties/{property_id}")
def get_property_detail(property_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return canonical property detail with provenance, freshness, and price history."""
    prop = db.get(Property, property_id)
    if prop is None:
        raise AppError(code="not_found", message="Property not found", status_code=404)

    loc = db.get(Location, prop.location_id) if prop.location_id else None
    snapshots = db.scalars(
        select(ListingSnapshot)
        .where(ListingSnapshot.property_id == prop.id)
        .order_by(ListingSnapshot.observed_at.asc())
    ).all()
    stale_days = get_settings().stale_listing_days

    return {
        "id": prop.id,
        "evidence_id": f"prop:{prop.id}",
        "title": prop.title,
        "description": prop.description,
        "category": prop.category,
        "property_type": prop.property_type,
        "purpose": prop.purpose,
        "price_pkr": prop.price_pkr,
        "price_formatted": format_pkr(prop.price_pkr),
        "price_label": "Asking price",
        "area_sqft": prop.area_sqft,
        "original_area_value": prop.original_area_value,
        "original_area_unit": prop.original_area_unit,
        "price_per_sqft": prop.price_per_sqft,
        "bedrooms": prop.bedrooms,
        "bathrooms": prop.bathrooms,
        "location": {
            "raw": prop.raw_location_text,
            "canonical_code": loc.canonical_code if loc else None,
            "city": loc.city if loc else "Lahore",
            "society": loc.society if loc else None,
            "phase": loc.phase if loc else None,
            "marla_sqft": loc.marla_sqft if loc else 272.25,
            "confidence": prop.location_confidence,
        },
        "latitude": prop.latitude,
        "longitude": prop.longitude,
        "completeness_score": prop.completeness_score,
        "is_synthetic": prop.is_synthetic,
        "is_outlier": prop.is_outlier,
        "outlier_reason": prop.outlier_reason,
        "is_stale": is_stale(prop.last_updated, threshold_days=stale_days),
        "last_updated": prop.last_updated.isoformat(),
        "price_history": [
            {
                "price_pkr": s.price_pkr,
                "price_formatted": format_pkr(s.price_pkr),
                "status": s.status,
                "observed_at": s.observed_at.isoformat(),
            }
            for s in snapshots
        ],
    }
