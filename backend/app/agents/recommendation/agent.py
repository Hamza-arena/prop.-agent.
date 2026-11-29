"""Deterministic user-weighted Recommendation Agent."""

import time

from app.schemas.agents import AgentResult, SearchResultItem
from app.schemas.investment import InvestmentAgentOutput
from app.schemas.orchestrator import (
    RecommendationAgentOutput,
    RecommendedProperty,
    UserPriorities,
)
from app.schemas.valuation import ValuationAgentOutput


class RecommendationAgent:
    """Combines Search, Valuation, Investment, and Risk signals deterministically."""

    model_version = "deterministic-ranker-v1"

    def run(
        self,
        *,
        items: list[SearchResultItem],
        valuations: dict[int, ValuationAgentOutput],
        investments: dict[int, InvestmentAgentOutput],
        risk_penalties: dict[int, float] | None = None,
        priorities: UserPriorities | None = None,
        max_budget_pkr: int | None = None,
        top_n: int = 5,
        trace_id: str = "",
    ) -> AgentResult[RecommendationAgentOutput]:
        start = time.perf_counter()
        weights = priorities or UserPriorities()
        penalties = risk_penalties or {}

        if not items:
            return AgentResult[RecommendationAgentOutput](
                status="insufficient_evidence",
                result=RecommendationAgentOutput(
                    shortlist=[],
                    weights_used=weights,
                    methodology_note="No candidate properties available to rank.",
                ),
                evidence_ids=[],
                confidence="low",
                confidence_score=0.1,
                warnings=["No candidate properties supplied to RecommendationAgent."],
                model_version=self.model_version,
                latency_ms=int((time.perf_counter() - start) * 1000),
                trace_id=trace_id,
            )

        total_w = max(
            weights.budget_weight + weights.location_weight + weights.yield_weight + weights.risk_weight,
            1e-6,
        )
        scored: list[tuple[float, RecommendedProperty]] = []
        all_evidence: list[str] = []

        for item in items:
            val = valuations.get(item.property_id)
            inv = investments.get(item.property_id)
            reasons: list[str] = []
            trade_offs: list[str] = []
            ev_ids: list[str] = [item.evidence_id]

            # 1. Budget / Fair-value attractiveness (0..1)
            if val and val.asking_vs_estimate_pct is not None:
                # Below estimate scores higher; > +20% above estimate scores lower
                budget_score = max(0.0, min(1.0, 0.7 - (val.asking_vs_estimate_pct / 100.0)))
                ev_ids.append(f"model:{val.model_version}")
                if val.asking_vs_estimate_pct <= 0:
                    reasons.append(
                        f"Asking price is {abs(val.asking_vs_estimate_pct):.1f}% below point estimate."
                    )
                elif val.asking_vs_estimate_pct > 10:
                    trade_offs.append(
                        f"Asking price is {val.asking_vs_estimate_pct:.1f}% above point estimate."
                    )
            elif max_budget_pkr and max_budget_pkr > 0:
                budget_score = max(0.0, min(1.0, 1.0 - (item.price_pkr / (max_budget_pkr * 1.2))))
            else:
                budget_score = 0.5

            # 2. Location / relevance score (0..1)
            loc_score = min(1.0, item.relevance_score * 25.0) if item.relevance_score > 0 else 0.5
            if item.matched_filters:
                reasons.append(f"Matches {', '.join(item.matched_filters)} criteria.")

            # 3. Net yield score (0..1; 6%+ net yield = 1.0)
            if inv:
                yield_score = max(0.0, min(1.0, inv.net_yield_pct / 6.0))
                ev_ids.append("formula:investment-v1")
                reasons.append(f"Estimated net yield {inv.net_yield_pct:.2f}% (assumption-based).")
            else:
                yield_score = 0.4

            # 4. Risk & freshness score (0..1)
            penalty = penalties.get(item.property_id, 0.0)
            if item.is_stale:
                penalty += 0.25
                trade_offs.append("Listing is older than the freshness threshold.")
            if item.is_outlier:
                penalty += 0.35
                trade_offs.append("Flagged as price/sqft outlier — needs review.")
            risk_score = max(0.0, 1.0 - penalty)

            composite = (
                weights.budget_weight * budget_score
                + weights.location_weight * loc_score
                + weights.yield_weight * yield_score
                + weights.risk_weight * risk_score
            ) / total_w

            all_evidence.extend(ev_ids)
            scored.append(
                (
                    round(composite, 4),
                    RecommendedProperty(
                        rank=0,
                        property_id=item.property_id,
                        title=item.title,
                        location_name=item.location_name,
                        asking_price_pkr=item.price_pkr,
                        asking_price_formatted=item.price_formatted,
                        estimated_value_pkr=val.estimate_pkr if val else None,
                        estimated_value_formatted=val.estimate_formatted if val else None,
                        net_yield_pct=inv.net_yield_pct if inv else None,
                        score=round(composite, 4),
                        reasons=reasons or ["Ranked by weighted multi-criteria match."],
                        trade_offs=trade_offs,
                        evidence_ids=list(dict.fromkeys(ev_ids)),
                    ),
                )
            )

        scored.sort(key=lambda pair: pair[0], reverse=True)
        shortlist: list[RecommendedProperty] = []
        for idx, (_score, rec) in enumerate(scored[:top_n], start=1):
            shortlist.append(rec.model_copy(update={"rank": idx}))

        return AgentResult[RecommendationAgentOutput](
            status="ok",
            result=RecommendationAgentOutput(
                shortlist=shortlist,
                weights_used=weights,
                methodology_note=(
                    "Deterministic weighted linear combination of budget/value, "
                    "location relevance, estimated net yield, and risk/freshness."
                ),
            ),
            evidence_ids=list(dict.fromkeys(all_evidence)),
            assumptions=[
                "Weights: "
                f"budget={weights.budget_weight}, location={weights.location_weight}, "
                f"yield={weights.yield_weight}, risk={weights.risk_weight}"
            ],
            confidence="medium",
            confidence_score=0.75,
            warnings=[],
            model_version=self.model_version,
            latency_ms=int((time.perf_counter() - start) * 1000),
            trace_id=trace_id,
        )
