"""Pydantic schemas for Investment Agent and Simulator API."""

from pydantic import BaseModel, Field


class InvestmentInput(BaseModel):
    """Editable assumptions for deterministic investment simulation."""

    property_id: int | None = None
    purchase_price_pkr: int = Field(gt=0)
    monthly_rent_pkr: int | None = Field(default=None, ge=0)
    transaction_cost_pct: float = Field(default=8.0, ge=0.0, le=50.0)
    renovation_cost_pkr: int = Field(default=0, ge=0)
    annual_maintenance_pkr: int = Field(default=120_000, ge=0)
    annual_property_tax_pkr: int = Field(default=30_000, ge=0)
    vacancy_rate_pct: float = Field(default=8.33, ge=0.0, le=100.0)

    # Optional financing / mortgage
    use_financing: bool = False
    down_payment_pct: float = Field(default=30.0, ge=0.0, le=100.0)
    loan_amount_pkr: int | None = Field(default=None, ge=0)
    annual_interest_rate_pct: float = Field(default=18.0, ge=0.0, le=60.0)
    loan_tenure_years: int = Field(default=15, ge=1, le=35)

    # Growth assumptions for 5/10-year projection
    annual_appreciation_pct: float = Field(default=8.0, ge=-20.0, le=50.0)
    annual_rent_growth_pct: float = Field(default=6.0, ge=-20.0, le=50.0)


class HorizonProjection(BaseModel):
    """Multi-year property value and cumulative cash-flow projection."""

    year: int
    projected_property_value_pkr: int
    projected_annual_rent_pkr: int
    cumulative_net_cash_flow_pkr: int
    total_projected_return_pct: float


class InvestmentAgentOutput(BaseModel):
    """Structured output of the deterministic Investment Agent."""

    purchase_price_pkr: int
    estimated_monthly_rent_pkr: int
    rent_estimation_method: str
    rent_confidence: str
    total_investment_pkr: int
    transaction_costs_pkr: int
    annual_gross_rent_pkr: int
    effective_annual_rent_pkr: int
    annual_expenses_pkr: int
    gross_yield_pct: float
    net_yield_pct: float
    monthly_mortgage_payment_pkr: int
    monthly_cash_flow_pkr: int
    cash_on_cash_roi_pct: float
    payback_years: float | None
    break_even_occupancy_pct: float | None
    projections: list[HorizonProjection] = Field(default_factory=list)
    limitation_note: str
