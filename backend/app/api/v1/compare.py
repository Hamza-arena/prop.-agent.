"""Side-by-side property comparison endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.investment import InvestmentAgent
from app.agents.valuation import ValuationAgent
from app.core.config import get_settings
from app.core.disclaimers import get_standard_disclaimers
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.data_pipeline.freshness import is_stale
from app.data_pipeline.normalizers import format_pkr
from app.db.models.geo import Location
from app.db.models.listings import Property
from app.db.session import get_db
from app.schemas.investment import InvestmentInput
from app.schemas.orchestrator import ComparedPropertyRow, CompareRequest, CompareResponse
from app.schemas.valuation import ValuationRequest

router = APIRouter()


@router.post("/compare", response_model=CompareResponse)
def compare_properties(
    payload: CompareRequest,
    db: Session = Depends(get_db),
) -> CompareResponse:
    """Compare 2 to 4 properties side-by-side across price, size, valuation, yield, and freshness."""
    trace_id = get_trace_id()
    stale_days = get_settings().stale_listing_days
    val_agent = ValuationAgent()
    inv_agent = InvestmentAgent()
    rows: list[ComparedPropertyRow] = []

    for pid in payload.property_ids:
        prop = db.get(Property, pid)
        if prop is None:
            raise AppError(code="not_found", message=f"Property {pid} not found", status_code=404)

        loc = db.get(Location, prop.location_id) if prop.location_id else None
        loc_name = (
            f"{loc.society} {loc.phase or ''}, {loc.city}".strip(", ")
            if loc
            else prop.raw_location_text
        )

        v_res = val_agent.run(db, request=ValuationRequest(property_id=pid), trace_id=trace_id)
        i_res = inv_agent.run(
            db,
            params=InvestmentInput(property_id=pid, purchase_price_pkr=prop.price_pkr),
            trace_id=trace_id,
        )

        ev_ids = [f"prop:{pid}"] + v_res.evidence_ids + i_res.evidence_ids
        rows.append(
            ComparedPropertyRow(
                property_id=pid,
                evidence_id=f"prop:{pid}",
                title=prop.title,
                location_name=loc_name,
                property_type=prop.property_type,
                area_sqft=prop.area_sqft,
                original_area_label=f"{prop.original_area_value:g} {prop.original_area_unit}",
                asking_price_pkr=prop.price_pkr,
                asking_price_formatted=format_pkr(prop.price_pkr),
                price_per_sqft=prop.price_per_sqft,
                estimated_value_pkr=v_res.result.estimate_pkr if v_res.result else None,
                estimated_value_formatted=v_res.result.estimate_formatted if v_res.result else None,
                asking_vs_estimate_pct=(
                    v_res.result.asking_vs_estimate_pct if v_res.result else None
                ),
                estimated_net_yield_pct=i_res.result.net_yield_pct if i_res.result else None,
                risk_status="needs_review" if prop.is_outlier else "no_outlier_flag",
                is_stale=is_stale(prop.last_updated, threshold_days=stale_days),
                is_synthetic=prop.is_synthetic,
                evidence_ids=list(dict.fromkeys(ev_ids)),
            )
        )

    return CompareResponse(properties=rows, disclaimers=get_standard_disclaimers())
