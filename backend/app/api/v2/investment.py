"""FastAPI v2.4.3 Investment Simulator & Yield router."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import (
    InvestmentAssumptions,
    InvestmentCalculateRequest,
    InvestmentScenarioCreateRequest,
    YieldPredictRequest,
)
from app.contracts.responses import (
    InvestmentAnalysisResponse,
    InvestmentScenarioComparisonResponse,
    InvestmentScenarioListResponse,
    InvestmentScenarioResponse,
    YieldEstimateResponse,
)
from app.db.models.analytics import InvestmentScenario
from app.db.models.listings import Property
from app.ml.serving import predict_valuation
from app.permissions.policy import record_audit
from app.services.investment_decimal import (
    calculate_investment_decimal,
    check_yield_comparability,
)

router = APIRouter(prefix="/api/v1", tags=["Investment Simulator"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


def _inv_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _resolve_property(db: Session, prop_uuid: uuid.UUID) -> Property:
    for row in db.scalars(select(Property)).all():
        if _inv_uuid("property", row.id) == prop_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")


def _resolve_owned_scenario(db: Session, *, scen_uuid: uuid.UUID, user_id: int) -> InvestmentScenario:
    for row in db.scalars(
        select(InvestmentScenario).where(InvestmentScenario.user_id == user_id)
    ).all():
        if _inv_uuid("scenario", row.id) == scen_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")


def _resolve_monthly_rent_decimal(
    db: Session,
    *,
    purchase_price_pkr: Decimal,
    explicit_rent: Decimal | None,
    prop: Property | None,
) -> Decimal:
    if explicit_rent is not None:
        return explicit_rent
    if prop is not None:
        pred = predict_valuation(
            db,
            purpose="rent",
            area_sqft=float(prop.area_sqft),
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            property_type=prop.property_type,
            latitude=prop.latitude,
            longitude=prop.longitude,
            area_median_ppsf=75.0,
        )
        return pred.estimate_pkr
    return (purchase_price_pkr * Decimal("0.004")).quantize(Decimal("1"))


@router.post("/yield/predict", response_model=YieldEstimateResponse)
def predict_yield(
    payload: YieldPredictRequest,
    request: Request,
    override_confirmed: bool = Query(default=False),
    override_reason: str | None = Query(default=None),
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> YieldEstimateResponse:
    """Compute Decimal gross and net rental yield with G-14 comparability gate."""
    prop: Property | None = None
    if payload.property_id is not None:
        prop = _resolve_property(db, payload.property_id)

    asking = payload.asking_price_pkr or (
        Decimal(str(prop.price_pkr)) if prop is not None else Decimal("1")
    )
    monthly_rent = _resolve_monthly_rent_decimal(
        db,
        purchase_price_pkr=asking,
        explicit_rent=payload.monthly_rent_pkr,
        prop=prop,
    )

    if prop is not None:
        # Find comparable rental benchmark if available to validate G-14 comparability
        rent_ref = db.scalar(
            select(Property).where(
                Property.purpose == "rent",
                Property.property_type == prop.property_type,
                Property.city_id == prop.city_id,
            )
        )
        if rent_ref is None:
            any_rent = db.scalar(select(Property).where(Property.purpose == "rent"))
            if any_rent is not None:
                ok, mismatches = check_yield_comparability(
                    sale_property_type=prop.property_type,
                    rent_property_type=any_rent.property_type,
                    sale_city_id=prop.city_id,
                    rent_city_id=any_rent.city_id,
                    override_confirmed=override_confirmed,
                    override_reason=override_reason,
                )
                if not ok:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Yield comparability check failed: {'; '.join(mismatches)}",
                    )
                if mismatches and override_confirmed:
                    record_audit(
                        db,
                        actor_user_id=principal.user.id,
                        action="yield_comparability_override",
                        resource_type="property",
                        resource_id=str(prop.id),
                        ip_address=request.client.host if request.client else None,
                        trace_id=request.state.trace_id,
                        after_json={"mismatches": mismatches, "reason": override_reason},
                    )
                    db.commit()

    assumptions = InvestmentAssumptions(
        purchase_price_pkr=asking,
        monthly_rent_pkr=monthly_rent,
        vacancy_rate_pct=payload.vacancy_rate_pct,
    )
    res = calculate_investment_decimal(assumptions, monthly_rent_pkr=monthly_rent)
    return YieldEstimateResponse(
        property_id=payload.property_id,
        asking_price_pkr=res.purchase_price_pkr,
        monthly_rent_pkr=res.estimated_monthly_rent_pkr,
        gross_yield_pct=res.gross_yield_pct,
        net_yield_pct=res.net_yield_pct,
        assumptions={
            "vacancy_rate_pct": str(payload.vacancy_rate_pct),
            "transaction_cost_pct": str(assumptions.transaction_cost_pct),
        },
        limitations=res.limitations,
    )


@router.post("/investment/calculate", response_model=InvestmentAnalysisResponse)
def calculate_investment(
    payload: InvestmentCalculateRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentAnalysisResponse:
    """Compute pure-Decimal annual-normalized investment analysis."""
    assert principal.user.id > 0
    prop = _resolve_property(db, payload.property_id) if payload.property_id is not None else None
    monthly_rent = _resolve_monthly_rent_decimal(
        db,
        purchase_price_pkr=payload.purchase_price_pkr,
        explicit_rent=payload.monthly_rent_pkr,
        prop=prop,
    )
    res = calculate_investment_decimal(payload, monthly_rent_pkr=monthly_rent)
    return InvestmentAnalysisResponse(
        id=None,
        property_id=payload.property_id,
        purchase_price_pkr=res.purchase_price_pkr,
        estimated_monthly_rent_pkr=res.estimated_monthly_rent_pkr,
        total_investment_pkr=res.total_investment_pkr,
        gross_yield_pct=res.gross_yield_pct,
        net_yield_pct=res.net_yield_pct,
        monthly_cash_flow_pkr=res.monthly_cash_flow_pkr,
        cash_on_cash_roi_pct=res.cash_on_cash_roi_pct,
        assumptions={
            "transaction_cost_pct": str(payload.transaction_cost_pct),
            "transaction_costs_pkr": str(res.transaction_costs_pkr),
            "all_constraints_met": res.all_constraints_met,
        },
        limitations=res.limitations,
        trace_id=request.state.trace_id,
    )


@router.post(
    "/investment/scenarios",
    response_model=InvestmentScenarioResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investment_scenario(
    payload: InvestmentScenarioCreateRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentScenarioResponse:
    """Persist an investment scenario owned by the authenticated caller."""
    prop = _resolve_property(db, payload.property_id)
    monthly_rent = _resolve_monthly_rent_decimal(
        db,
        purchase_price_pkr=payload.assumptions.purchase_price_pkr,
        explicit_rent=payload.assumptions.monthly_rent_pkr,
        prop=prop,
    )
    res = calculate_investment_decimal(payload.assumptions, monthly_rent_pkr=monthly_rent)
    assump_dict: dict[str, Any] = {
        k: str(v) if isinstance(v, Decimal) else v
        for k, v in payload.assumptions.model_dump().items()
    }
    output_dict: dict[str, Any] = {
        "purchase_price_pkr": str(res.purchase_price_pkr),
        "estimated_monthly_rent_pkr": str(res.estimated_monthly_rent_pkr),
        "total_investment_pkr": str(res.total_investment_pkr),
        "gross_yield_pct": str(res.gross_yield_pct),
        "net_yield_pct": str(res.net_yield_pct),
        "monthly_cash_flow_pkr": str(res.monthly_cash_flow_pkr),
        "cash_on_cash_roi_pct": str(res.cash_on_cash_roi_pct),
        "all_constraints_met": res.all_constraints_met,
        "limitations": res.limitations,
    }
    row = InvestmentScenario(
        user_id=principal.user.id,
        property_id=prop.id,
        name=payload.scenario_name,
        assumptions_json=assump_dict,
        results_json=output_dict,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    analysis = InvestmentAnalysisResponse(
        id=_inv_uuid("scenario", row.id),
        property_id=payload.property_id,
        purchase_price_pkr=res.purchase_price_pkr,
        estimated_monthly_rent_pkr=res.estimated_monthly_rent_pkr,
        total_investment_pkr=res.total_investment_pkr,
        gross_yield_pct=res.gross_yield_pct,
        net_yield_pct=res.net_yield_pct,
        monthly_cash_flow_pkr=res.monthly_cash_flow_pkr,
        cash_on_cash_roi_pct=res.cash_on_cash_roi_pct,
        assumptions={"all_constraints_met": res.all_constraints_met},
        limitations=res.limitations,
        trace_id=request.state.trace_id,
    )
    return InvestmentScenarioResponse(
        id=_inv_uuid("scenario", row.id),
        property_id=payload.property_id,
        scenario_name=row.name,
        input_assumptions=assump_dict,
        output_metrics=analysis,
        created_at=row.created_at,
    )


@router.get("/investment/scenarios", response_model=InvestmentScenarioListResponse)
def list_investment_scenarios(
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> InvestmentScenarioListResponse:
    """List saved investment scenarios owned by the authenticated caller."""
    rows = list(
        db.scalars(
            select(InvestmentScenario)
            .where(InvestmentScenario.user_id == principal.user.id)
            .order_by(InvestmentScenario.id.desc())
        ).all()
    )
    items: list[InvestmentScenarioResponse] = []
    for row in rows:
        res_j = row.results_json
        prop_uuid = _inv_uuid("property", row.property_id or 0)
        scen_uuid = _inv_uuid("scenario", row.id)
        analysis = InvestmentAnalysisResponse(
            id=scen_uuid,
            property_id=prop_uuid,
            purchase_price_pkr=Decimal(str(res_j["purchase_price_pkr"])),
            estimated_monthly_rent_pkr=Decimal(str(res_j["estimated_monthly_rent_pkr"])),
            total_investment_pkr=Decimal(str(res_j["total_investment_pkr"])),
            gross_yield_pct=Decimal(str(res_j["gross_yield_pct"])),
            net_yield_pct=Decimal(str(res_j["net_yield_pct"])),
            monthly_cash_flow_pkr=Decimal(str(res_j["monthly_cash_flow_pkr"])),
            cash_on_cash_roi_pct=Decimal(str(res_j["cash_on_cash_roi_pct"])),
            assumptions={"all_constraints_met": bool(res_j.get("all_constraints_met", False))},
            limitations=[str(x) for x in res_j.get("limitations", [])],
        )
        items.append(
            InvestmentScenarioResponse(
                id=scen_uuid,
                property_id=prop_uuid,
                scenario_name=row.name,
                input_assumptions=row.assumptions_json,
                output_metrics=analysis,
                created_at=row.created_at,
            )
        )
    return InvestmentScenarioListResponse(items=items, total=len(items))


@router.post("/investment/scenarios/compare", response_model=InvestmentScenarioComparisonResponse)
def compare_investment_scenarios(
    scenario_ids: list[uuid.UUID] = Query(..., min_length=2, max_length=10),
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> InvestmentScenarioComparisonResponse:
    """Compare 2 to 10 saved investment scenarios side-by-side."""
    scenarios: list[InvestmentScenarioResponse] = []
    for sid in scenario_ids:
        row = _resolve_owned_scenario(db, scen_uuid=sid, user_id=principal.user.id)
        res_j = row.results_json
        prop_uuid = _inv_uuid("property", row.property_id or 0)
        analysis = InvestmentAnalysisResponse(
            id=sid,
            property_id=prop_uuid,
            purchase_price_pkr=Decimal(str(res_j["purchase_price_pkr"])),
            estimated_monthly_rent_pkr=Decimal(str(res_j["estimated_monthly_rent_pkr"])),
            total_investment_pkr=Decimal(str(res_j["total_investment_pkr"])),
            gross_yield_pct=Decimal(str(res_j["gross_yield_pct"])),
            net_yield_pct=Decimal(str(res_j["net_yield_pct"])),
            monthly_cash_flow_pkr=Decimal(str(res_j["monthly_cash_flow_pkr"])),
            cash_on_cash_roi_pct=Decimal(str(res_j["cash_on_cash_roi_pct"])),
            assumptions={"all_constraints_met": bool(res_j.get("all_constraints_met", False))},
            limitations=[str(x) for x in res_j.get("limitations", [])],
        )
        scenarios.append(
            InvestmentScenarioResponse(
                id=sid,
                property_id=prop_uuid,
                scenario_name=row.name,
                input_assumptions=row.assumptions_json,
                output_metrics=analysis,
                created_at=row.created_at,
            )
        )
    best = max(scenarios, key=lambda s: s.output_metrics.net_yield_pct)
    notes = [
        f"Highest net yield: {best.scenario_name} ({best.output_metrics.net_yield_pct}%).",
        "All figures are assumption-based projections and not guaranteed returns.",
    ]
    return InvestmentScenarioComparisonResponse(scenarios=scenarios, comparison_notes=notes)
