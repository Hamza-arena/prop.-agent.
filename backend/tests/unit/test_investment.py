"""Unit tests for deterministic investment formulas, edge cases, and InvestmentAgent."""

from app.agents.investment import InvestmentAgent
from app.schemas.investment import InvestmentInput
from app.services.investment import calculate_investment_metrics, compute_monthly_mortgage


def test_hand_calculated_investment_fixtures() -> None:
    """Verify exact Gross Yield, Net Yield, Cash Flow, Payback, and Break-Even formulas."""
    # Purchase = 20,000,000 (2 Crore)
    # Tx costs = 5% = 1,000,000; Renovation = 1,000,000 -> Total Investment = 22,000,000
    # Monthly rent = 100,000 -> Annual Gross Rent = 1,200,000
    # Gross Yield = (1,200,000 / 20,000,000) * 100 = 6.00%
    # Vacancy = 10% -> Effective Annual Rent = 1,080,000
    # Expenses = 100,000 + 100,000 = 200,000 -> Annual NOI = 880,000
    # Net Yield = (880,000 / 22,000,000) * 100 = 4.00%
    # Payback = 22,000,000 / 880,000 = 25.00 years
    # Break-Even Occupancy = (200,000 / 1,200,000) * 100 = 16.67%
    params = InvestmentInput(
        purchase_price_pkr=20_000_000,
        monthly_rent_pkr=100_000,
        transaction_cost_pct=5.0,
        renovation_cost_pkr=1_000_000,
        annual_maintenance_pkr=100_000,
        annual_property_tax_pkr=100_000,
        vacancy_rate_pct=10.0,
    )
    out, warnings = calculate_investment_metrics(params, monthly_rent_pkr=100_000)
    assert out.total_investment_pkr == 22_000_000
    assert out.gross_yield_pct == 6.0
    assert out.net_yield_pct == 4.0
    assert out.payback_years == 25.0
    assert out.break_even_occupancy_pct == 16.67
    assert out.monthly_cash_flow_pkr == round(880_000 / 12)
    assert len(out.projections) == 2
    assert [p.year for p in out.projections] == [5, 10]
    assert warnings == []


def test_edge_cases_zero_rent_100pct_vacancy_and_loan_gt_price() -> None:
    # 1. Zero rent
    zero_rent = InvestmentInput(
        purchase_price_pkr=10_000_000,
        monthly_rent_pkr=0,
        vacancy_rate_pct=0.0,
    )
    out_zero, warn_zero = calculate_investment_metrics(zero_rent, monthly_rent_pkr=0)
    assert out_zero.gross_yield_pct == 0.0
    assert out_zero.payback_years is None
    assert out_zero.break_even_occupancy_pct is None
    assert len(warn_zero) >= 2

    # 2. 100% vacancy
    full_vac = InvestmentInput(
        purchase_price_pkr=10_000_000,
        monthly_rent_pkr=50_000,
        vacancy_rate_pct=100.0,
    )
    out_vac, _ = calculate_investment_metrics(full_vac, monthly_rent_pkr=50_000)
    assert out_vac.effective_annual_rent_pkr == 0
    assert out_vac.net_yield_pct < 0
    assert out_vac.payback_years is None

    # 3. Loan larger than purchase price
    big_loan = InvestmentInput(
        purchase_price_pkr=10_000_000,
        monthly_rent_pkr=50_000,
        use_financing=True,
        loan_amount_pkr=12_000_000,
        annual_interest_rate_pct=12.0,
        loan_tenure_years=10,
    )
    out_loan, warn_loan = calculate_investment_metrics(big_loan, monthly_rent_pkr=50_000)
    assert out_loan.monthly_mortgage_payment_pkr == compute_monthly_mortgage(12_000_000, 12.0, 10)
    assert any("exceeds purchase price" in w for w in warn_loan)


def test_investment_agent_envelope_never_guarantees_returns() -> None:
    res = InvestmentAgent().run(
        None,
        params=InvestmentInput(purchase_price_pkr=30_000_000),
        trace_id="t-inv-1",
    )
    assert res.status == "ok"
    assert res.result is not None
    assert "never guaranteed" in res.result.limitation_note.lower()
    assert len(res.evidence_ids) >= 1
