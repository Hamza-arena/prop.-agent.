"""100% deterministic investment formulas and rent estimator (no LLM arithmetic)."""

import statistics

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.disclaimers import INVESTMENT_DISCLAIMER
from app.db.models.geo import Location
from app.db.models.listings import Property
from app.schemas.investment import HorizonProjection, InvestmentAgentOutput, InvestmentInput


def estimate_monthly_rent(
    db: Session,
    *,
    property_id: int | None,
    purchase_price_pkr: int,
) -> tuple[int, str, str, list[str], list[str]]:
    """Estimate monthly rent from comparable rental records or fallback heuristic.

    Returns: (monthly_rent_pkr, method, confidence, evidence_ids, warnings).
    """
    if property_id is not None:
        prop = db.get(Property, property_id)
        if prop is not None:
            loc = db.get(Location, prop.location_id) if prop.location_id else None
            canon_code = loc.canonical_code if loc else None
            rent_rows = list(
                db.execute(
                    select(Property, Location)
                    .outerjoin(Location, Property.location_id == Location.id)
                    .where(
                        Property.purpose == "rent",
                        Property.property_type == prop.property_type,
                        Property.is_canonical.is_(True),
                        Property.area_sqft > 0,
                    )
                ).all()
            )
            same_area = [
                (r, l_obj)
                for r, l_obj in rent_rows
                if canon_code and l_obj and l_obj.canonical_code == canon_code
            ]
            pool = same_area if len(same_area) >= 3 else rent_rows
            if pool:
                rent_ppsf = statistics.median(r.price_pkr / r.area_sqft for r, _ in pool)
                est_rent = int(round((rent_ppsf * prop.area_sqft) / 1_000) * 1_000)
                conf = "medium" if len(same_area) >= 3 else "low"
                method = (
                    f"comparable_area_median ({len(same_area)} area rentals)"
                    if len(same_area) >= 3
                    else f"city_type_median_fallback ({len(pool)} city rentals)"
                )
                warnings = (
                    []
                    if len(same_area) >= 3
                    else ["Limited rental comparables in this area; used city-wide median rent/sqft."]
                )
                return (
                    max(est_rent, 5_000),
                    method,
                    conf,
                    [f"prop:{r.id}" for r, _ in pool[:5]],
                    warnings,
                )

    # Rule-of-thumb fallback (~0.40% of purchase price per month)
    est = int(round((purchase_price_pkr * 0.004) / 1_000) * 1_000)
    return (
        max(est, 0),
        "price_to_rent_heuristic_0.4pct_monthly",
        "low",
        [],
        ["No rental comparables available; used 0.4% monthly heuristic (low confidence)."],
    )


def compute_monthly_mortgage(
    principal_pkr: int,
    annual_interest_rate_pct: float,
    tenure_years: int,
) -> int:
    """Compute monthly mortgage payment using standard annuity formula."""
    if principal_pkr <= 0:
        return 0
    months = tenure_years * 12
    monthly_rate = (annual_interest_rate_pct / 100.0) / 12.0
    if monthly_rate <= 0:
        return int(round(principal_pkr / months))
    factor = (1.0 + monthly_rate) ** months
    payment = principal_pkr * (monthly_rate * factor) / (factor - 1.0)
    return int(round(payment))


def calculate_investment_metrics(
    params: InvestmentInput,
    *,
    monthly_rent_pkr: int,
    rent_method: str = "user_provided",
    rent_confidence: str = "medium",
) -> tuple[InvestmentAgentOutput, list[str]]:
    """Execute all deterministic investment formulas (`AGENTS.md` §13)."""
    warnings: list[str] = []
    price = params.purchase_price_pkr
    transaction_costs = int(round(price * (params.transaction_cost_pct / 100.0)))
    total_investment = price + transaction_costs + params.renovation_cost_pkr

    annual_gross_rent = monthly_rent_pkr * 12
    occupancy_factor = max(0.0, 1.0 - (params.vacancy_rate_pct / 100.0))
    effective_annual_rent = int(round(annual_gross_rent * occupancy_factor))
    annual_expenses = params.annual_maintenance_pkr + params.annual_property_tax_pkr

    # Gross Yield % = (Annual Rent / Purchase Price) * 100
    gross_yield_pct = round((annual_gross_rent / price) * 100.0, 2)

    # Net Yield % = ((Effective Annual Rental Income - Annual Expenses) / Total Investment) * 100
    annual_net_operating_income = effective_annual_rent - annual_expenses
    net_yield_pct = round((annual_net_operating_income / max(total_investment, 1)) * 100.0, 2)

    # Optional financing
    monthly_mortgage = 0
    initial_cash_outlay = total_investment
    if params.use_financing:
        if params.loan_amount_pkr is not None:
            loan_principal = params.loan_amount_pkr
            down_payment = max(0, price - loan_principal)
            if loan_principal > price:
                warnings.append("Loan amount exceeds purchase price; equity starts negative.")
        else:
            down_payment = int(round(price * (params.down_payment_pct / 100.0)))
            loan_principal = max(0, price - down_payment)

        monthly_mortgage = compute_monthly_mortgage(
            loan_principal,
            params.annual_interest_rate_pct,
            params.loan_tenure_years,
        )
        initial_cash_outlay = down_payment + transaction_costs + params.renovation_cost_pkr

    annual_debt_service = monthly_mortgage * 12
    annual_cash_flow = annual_net_operating_income - annual_debt_service
    monthly_cash_flow = int(round(annual_cash_flow / 12.0))

    if initial_cash_outlay > 0:
        cash_on_cash_roi_pct = round((annual_cash_flow / initial_cash_outlay) * 100.0, 2)
    else:
        cash_on_cash_roi_pct = 0.0
        warnings.append("Initial cash outlay is 0; Cash-on-Cash ROI set to 0.0%.")

    # Payback years (unlevered total investment / annual NOI, or None if NOI <= 0)
    payback_years: float | None = None
    if annual_net_operating_income > 0:
        payback_years = round(total_investment / annual_net_operating_income, 2)
    else:
        warnings.append("Net operating income is <= 0; payback period is undefined.")

    # Break-even occupancy % = (Annual Expenses + Annual Debt Service) / Annual Gross Rent * 100
    break_even_occupancy_pct: float | None = None
    if annual_gross_rent > 0:
        break_even_occupancy_pct = round(
            ((annual_expenses + annual_debt_service) / annual_gross_rent) * 100.0, 2
        )
    else:
        warnings.append("Annual gross rent is 0; break-even occupancy is undefined.")

    # 5-year and 10-year projections
    projections: list[HorizonProjection] = []
    cum_cf = 0
    for yr in range(1, 11):
        proj_val = int(round(price * ((1.0 + params.annual_appreciation_pct / 100.0) ** yr)))
        proj_gross_rent = int(
            round(annual_gross_rent * ((1.0 + params.annual_rent_growth_pct / 100.0) ** (yr - 1)))
        )
        proj_eff_rent = int(round(proj_gross_rent * occupancy_factor))
        yr_cf = proj_eff_rent - annual_expenses - annual_debt_service
        cum_cf += yr_cf
        if yr in (5, 10):
            total_gain = (proj_val - price) + cum_cf - transaction_costs - params.renovation_cost_pkr
            ret_pct = round((total_gain / max(initial_cash_outlay, 1)) * 100.0, 2)
            projections.append(
                HorizonProjection(
                    year=yr,
                    projected_property_value_pkr=proj_val,
                    projected_annual_rent_pkr=proj_gross_rent,
                    cumulative_net_cash_flow_pkr=cum_cf,
                    total_projected_return_pct=ret_pct,
                )
            )

    output = InvestmentAgentOutput(
        purchase_price_pkr=price,
        estimated_monthly_rent_pkr=monthly_rent_pkr,
        rent_estimation_method=rent_method,
        rent_confidence=rent_confidence,
        total_investment_pkr=total_investment,
        transaction_costs_pkr=transaction_costs,
        annual_gross_rent_pkr=annual_gross_rent,
        effective_annual_rent_pkr=effective_annual_rent,
        annual_expenses_pkr=annual_expenses,
        gross_yield_pct=gross_yield_pct,
        net_yield_pct=net_yield_pct,
        monthly_mortgage_payment_pkr=monthly_mortgage,
        monthly_cash_flow_pkr=monthly_cash_flow,
        cash_on_cash_roi_pct=cash_on_cash_roi_pct,
        payback_years=payback_years,
        break_even_occupancy_pct=break_even_occupancy_pct,
        projections=projections,
        limitation_note=INVESTMENT_DISCLAIMER,
    )
    return output, warnings
