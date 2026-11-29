"""Investment Agent returning the standard AgentResult envelope."""

import time

from sqlalchemy.orm import Session

from app.core.disclaimers import TAX_RATES_NOTICE
from app.schemas.agents import AgentResult
from app.schemas.investment import InvestmentAgentOutput, InvestmentInput
from app.services.investment import calculate_investment_metrics, estimate_monthly_rent


class InvestmentAgent:
    """Deterministic financial modeling and rent estimation agent."""

    model_version = "deterministic-finance-v1"

    def run(
        self,
        db: Session | None,
        *,
        params: InvestmentInput,
        trace_id: str = "",
    ) -> AgentResult[InvestmentAgentOutput]:
        start = time.perf_counter()
        evidence_ids: list[str] = ["formula:investment-v1"]
        warnings: list[str] = []

        if params.monthly_rent_pkr is not None:
            rent_pkr = params.monthly_rent_pkr
            rent_method = "user_provided"
            rent_conf = "high"
        elif db is not None:
            rent_pkr, rent_method, rent_conf, rent_ev, rent_warn = estimate_monthly_rent(
                db,
                property_id=params.property_id,
                purchase_price_pkr=params.purchase_price_pkr,
            )
            evidence_ids.extend(rent_ev)
            warnings.extend(rent_warn)
        else:
            rent_pkr = int(round((params.purchase_price_pkr * 0.004) / 1_000) * 1_000)
            rent_method = "price_to_rent_heuristic_0.4pct_monthly"
            rent_conf = "low"
            warnings.append("No database session; used 0.4% monthly rent heuristic.")

        if params.property_id is not None:
            evidence_ids.append(f"prop:{params.property_id}")

        output, calc_warnings = calculate_investment_metrics(
            params,
            monthly_rent_pkr=rent_pkr,
            rent_method=rent_method,
            rent_confidence=rent_conf,
        )
        warnings.extend(calc_warnings)
        latency_ms = int((time.perf_counter() - start) * 1000)

        conf_label = "high" if rent_conf == "high" else ("medium" if rent_conf == "medium" else "low")
        conf_score = 0.85 if conf_label == "high" else (0.65 if conf_label == "medium" else 0.40)

        return AgentResult[InvestmentAgentOutput](
            status="ok",
            result=output,
            evidence_ids=evidence_ids,
            assumptions=[
                f"Vacancy rate: {params.vacancy_rate_pct}%",
                f"Transaction costs: {params.transaction_cost_pct}% ({TAX_RATES_NOTICE})",
                f"Annual appreciation: {params.annual_appreciation_pct}%, rent growth: {params.annual_rent_growth_pct}%",
            ],
            confidence=conf_label,  # type: ignore[arg-type]
            confidence_score=conf_score,
            warnings=warnings,
            model_version=self.model_version,
            latency_ms=latency_ms,
            trace_id=trace_id,
        )
