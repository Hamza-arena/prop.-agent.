"""Phase 9 Investment Simulator: 100% Decimal annual-normalized engine + G-14 yield comparability."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, getcontext

from app.contracts.requests import InvestmentAssumptions

getcontext().prec = 28

_Q_PKR = Decimal("1")
_Q_PCT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DecimalInvestmentResult:
    """Exact Decimal investment metrics with server-derived all_constraints_met (H-04)."""

    purchase_price_pkr: Decimal
    estimated_monthly_rent_pkr: Decimal
    transaction_costs_pkr: Decimal
    total_investment_pkr: Decimal
    gross_yield_pct: Decimal
    net_yield_pct: Decimal
    monthly_cash_flow_pkr: Decimal
    cash_on_cash_roi_pct: Decimal
    all_constraints_met: bool
    limitations: list[str]


def _q_pkr(val: Decimal) -> Decimal:
    return val.quantize(_Q_PKR, rounding=ROUND_HALF_UP)


def _q_pct(val: Decimal) -> Decimal:
    return val.quantize(_Q_PCT, rounding=ROUND_HALF_UP)


def compute_monthly_mortgage_decimal(
    principal_pkr: Decimal,
    annual_interest_rate_pct: Decimal,
    tenure_years: int,
) -> Decimal:
    """Compute monthly annuity mortgage payment using pure Decimal arithmetic."""
    if principal_pkr <= Decimal("0"):
        return Decimal("0")
    if tenure_years < 1 or tenure_years > 35:
        raise ValueError("loan_tenure_years must be between 1 and 35")
    months = Decimal(tenure_years * 12)
    monthly_rate = (annual_interest_rate_pct / Decimal("100")) / Decimal("12")
    if monthly_rate <= Decimal("0"):
        return _q_pkr(principal_pkr / months)
    factor = (Decimal("1") + monthly_rate) ** int(months)
    payment = principal_pkr * (monthly_rate * factor) / (factor - Decimal("1"))
    return _q_pkr(payment)


def calculate_investment_decimal(
    assumptions: InvestmentAssumptions,
    *,
    monthly_rent_pkr: Decimal,
    holding_years: int = 5,
    min_target_net_yield_pct: Decimal = Decimal("3.00"),
) -> DecimalInvestmentResult:
    """Run annual-normalized pure-Decimal investment simulation (no floats)."""
    if holding_years < 1 or holding_years > 30:
        raise ValueError("holding_years must be between 1 and 30")
    if monthly_rent_pkr < Decimal("0"):
        raise ValueError("monthly_rent_pkr must be non-negative")

    purchase = assumptions.purchase_price_pkr
    tx_costs = _q_pkr(purchase * (assumptions.transaction_cost_pct / Decimal("100")))
    renovation = assumptions.renovation_cost_pkr
    total_acquisition_cost = purchase + tx_costs + renovation

    if assumptions.use_financing:
        if assumptions.loan_amount_pkr is not None:
            loan_principal = min(assumptions.loan_amount_pkr, purchase)
            down_payment = purchase - loan_principal
        else:
            down_payment = _q_pkr(purchase * (assumptions.down_payment_pct / Decimal("100")))
            loan_principal = purchase - down_payment
        cash_invested = down_payment + tx_costs + renovation
        monthly_mortgage = compute_monthly_mortgage_decimal(
            loan_principal,
            assumptions.annual_interest_rate_pct,
            assumptions.loan_tenure_years,
        )
    else:
        cash_invested = total_acquisition_cost
        monthly_mortgage = Decimal("0")

    cash_invested = max(cash_invested, Decimal("1"))

    annual_gross_rent = monthly_rent_pkr * Decimal("12")
    occupancy = Decimal("1") - (assumptions.vacancy_rate_pct / Decimal("100"))
    annual_effective_rent = annual_gross_rent * occupancy
    annual_expenses = assumptions.annual_maintenance_pkr + assumptions.annual_property_tax_pkr
    annual_noi = annual_effective_rent - annual_expenses
    annual_debt_service = monthly_mortgage * Decimal("12")
    annual_cash_flow = annual_noi - annual_debt_service
    monthly_cash_flow = _q_pkr(annual_cash_flow / Decimal("12"))

    gross_yield = _q_pct((annual_gross_rent / purchase) * Decimal("100"))
    net_yield = _q_pct((annual_noi / total_acquisition_cost) * Decimal("100"))
    coc_roi = _q_pct((annual_cash_flow / cash_invested) * Decimal("100"))

    # H-04: server-derived constraint satisfaction (never client-supplied)
    all_constraints_met = (
        net_yield >= min_target_net_yield_pct
        and monthly_cash_flow >= Decimal("0")
        and assumptions.annual_appreciation_pct >= Decimal("-20")
    )

    limitations = [
        "Assumptions-based projection only; never guaranteed or risk-free.",
        "Taxes, stamp duties, and maintenance rates should be verified against current provincial schedules.",
    ]
    return DecimalInvestmentResult(
        purchase_price_pkr=_q_pkr(purchase),
        estimated_monthly_rent_pkr=_q_pkr(monthly_rent_pkr),
        transaction_costs_pkr=tx_costs,
        total_investment_pkr=_q_pkr(cash_invested),
        gross_yield_pct=gross_yield,
        net_yield_pct=net_yield,
        monthly_cash_flow_pkr=monthly_cash_flow,
        cash_on_cash_roi_pct=coc_roi,
        all_constraints_met=all_constraints_met,
        limitations=limitations,
    )


def check_yield_comparability(
    *,
    sale_property_type: str,
    rent_property_type: str,
    sale_city_id: int | None,
    rent_city_id: int | None,
    override_confirmed: bool = False,
    override_reason: str | None = None,
) -> tuple[bool, list[str]]:
    """G-14 yield comparability gate: block mismatched pairs unless server-audited override confirmed."""
    mismatches: list[str] = []
    if sale_property_type != rent_property_type:
        mismatches.append(
            f"Property type mismatch: sale={sale_property_type} vs rent={rent_property_type}"
        )
    if sale_city_id is not None and rent_city_id is not None and sale_city_id != rent_city_id:
        mismatches.append(f"City mismatch: sale_city_id={sale_city_id} vs rent_city_id={rent_city_id}")

    if not mismatches:
        return True, []
    if override_confirmed and override_reason and len(override_reason.strip()) >= 5:
        return True, mismatches
    return False, mismatches
