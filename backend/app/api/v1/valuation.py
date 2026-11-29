"""Valuation and comparables API endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.valuation import ValuationAgent
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.db.models.geo import Location
from app.db.models.listings import Property
from app.db.session import get_db
from app.ml.inference import find_comparables
from app.ml.training import train_valuation_models
from app.schemas.agents import AgentResult
from app.schemas.valuation import ComparableItem, ValuationAgentOutput, ValuationRequest

router = APIRouter()


@router.post("/valuation/estimate", response_model=AgentResult[ValuationAgentOutput])
def estimate_valuation(
    payload: ValuationRequest,
    db: Session = Depends(get_db),
) -> AgentResult[ValuationAgentOutput]:
    """Estimate fair value with prediction interval and comparable evidence."""
    return ValuationAgent().run(db, request=payload, trace_id=get_trace_id())


@router.get("/properties/{property_id}/valuation", response_model=AgentResult[ValuationAgentOutput])
def get_property_valuation(
    property_id: int,
    db: Session = Depends(get_db),
) -> AgentResult[ValuationAgentOutput]:
    """Return valuation estimate for a persisted property."""
    return ValuationAgent().run(
        db,
        request=ValuationRequest(property_id=property_id),
        trace_id=get_trace_id(),
    )


@router.get("/properties/{property_id}/comparables", response_model=list[ComparableItem])
def get_property_comparables(
    property_id: int,
    limit: int = 5,
    db: Session = Depends(get_db),
) -> list[ComparableItem]:
    """Return top comparable properties for a given property."""
    prop = db.get(Property, property_id)
    if prop is None:
        raise AppError(code="not_found", message="Property not found", status_code=404)
    loc = db.get(Location, prop.location_id) if prop.location_id else None
    return find_comparables(
        db,
        canonical_code=loc.canonical_code if loc else None,
        property_type=prop.property_type,
        area_sqft=prop.area_sqft,
        exclude_property_id=prop.id,
        limit=min(limit, 20),
    )


@router.post("/valuation/train")
def trigger_valuation_training(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Train valuation models (baselines + XGBoost + conformal) and log metrics."""
    bundle = train_valuation_models(db, save_artifact=True)
    db.commit()
    return {"version": bundle.version, "metrics": bundle.metrics}
