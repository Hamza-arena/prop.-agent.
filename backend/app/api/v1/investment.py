"""Investment simulator, cost profiles, and saved scenarios endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.investment import InvestmentAgent
from app.core.disclaimers import TAX_RATES_NOTICE
from app.core.logging import get_trace_id
from app.db.models.analytics import CostProfile, InvestmentScenario
from app.db.session import get_db
from app.schemas.agents import AgentResult
from app.schemas.investment import InvestmentAgentOutput, InvestmentInput

router = APIRouter()


class SaveScenarioRequest(BaseModel):
    """Save an investment simulation scenario."""

    name: str = Field(min_length=1, max_length=128)
    assumptions: InvestmentInput


@router.post("/investment/simulate", response_model=AgentResult[InvestmentAgentOutput])
def simulate_investment(
    payload: InvestmentInput,
    db: Session = Depends(get_db),
) -> AgentResult[InvestmentAgentOutput]:
    """Run deterministic investment yield, ROI, cash-flow, and projection simulation."""
    return InvestmentAgent().run(db, params=payload, trace_id=get_trace_id())


@router.get("/cost-profiles")
def list_cost_profiles(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return editable transaction cost/tax profiles (flagged as placeholders)."""
    profiles = db.scalars(select(CostProfile).order_by(CostProfile.id)).all()
    return {
        "notice": TAX_RATES_NOTICE,
        "profiles": [
            {
                "id": p.id,
                "name": p.name,
                "province": p.province,
                "stamp_duty_pct": p.stamp_duty_pct,
                "cvt_pct": p.cvt_pct,
                "withholding_tax_pct": p.withholding_tax_pct,
                "registration_fee_pct": p.registration_fee_pct,
                "agent_commission_pct": p.agent_commission_pct,
                "total_pct": round(
                    p.stamp_duty_pct
                    + p.cvt_pct
                    + p.withholding_tax_pct
                    + p.registration_fee_pct
                    + p.agent_commission_pct,
                    2,
                ),
                "is_placeholder": p.is_placeholder,
                "disclaimer_note": p.disclaimer_note,
            }
            for p in profiles
        ],
    }


@router.post("/investment/scenarios")
def save_scenario(
    payload: SaveScenarioRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Persist a deterministic investment simulation scenario."""
    res = InvestmentAgent().run(db, params=payload.assumptions, trace_id=get_trace_id())
    scenario = InvestmentScenario(
        property_id=payload.assumptions.property_id,
        name=payload.name,
        assumptions_json=payload.assumptions.model_dump(),
        results_json=res.result.model_dump() if res.result else {},
    )
    db.add(scenario)
    db.commit()
    db.refresh(scenario)
    return {"id": scenario.id, "name": scenario.name, "results": scenario.results_json}


@router.get("/investment/scenarios")
def list_scenarios(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """List saved investment scenarios."""
    rows = db.scalars(select(InvestmentScenario).order_by(InvestmentScenario.id.desc())).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "property_id": r.property_id,
            "assumptions": r.assumptions_json,
            "results": r.results_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
