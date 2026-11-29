"""Search Agent returning the standard AgentResult envelope."""

import time

from sqlalchemy.orm import Session

from app.geo.resolver import LocationResolver
from app.retrieval.hybrid import hybrid_search
from app.retrieval.query_parser import parse_nl_query_deterministic
from app.schemas.agents import AgentResult, SearchAgentOutput, SearchFilters


class SearchAgent:
    """Hybrid search agent with deterministic NL parsing and RRF retrieval."""

    model_version = "hybrid-rrf-v1"

    def run(
        self,
        db: Session,
        *,
        query: str = "",
        explicit_filters: SearchFilters | None = None,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "relevance",
        trace_id: str = "",
    ) -> AgentResult[SearchAgentOutput]:
        start = time.perf_counter()
        resolver = LocationResolver.from_db(db)
        parsed = (
            parse_nl_query_deterministic(query, resolver=resolver)
            if query.strip()
            else SearchFilters()
        )

        # Explicit UI filters override NL-parsed defaults when provided
        effective = parsed
        if explicit_filters is not None:
            updates = {
                k: v
                for k, v in explicit_filters.model_dump(exclude_unset=True).items()
                if v is not None
            }
            effective = parsed.model_copy(update=updates)

        total, items, relaxed = hybrid_search(
            db,
            query=query,
            filters=effective,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        warnings: list[str] = []
        if any(item.is_synthetic for item in items):
            warnings.append("Results include synthetic illustrative listings (not real market data).")
        if any(item.is_stale for item in items):
            warnings.append("Some matched listings are older than the freshness threshold.")

        if total == 0:
            return AgentResult[SearchAgentOutput](
                status="insufficient_evidence",
                result=SearchAgentOutput(
                    query=query,
                    parsed_filters=effective,
                    total_matches=0,
                    items=[],
                    relaxed_suggestions=relaxed,
                    used_llm_parser=False,
                ),
                evidence_ids=[],
                assumptions=[f"Applied filters: {effective.model_dump(exclude_none=True)}"],
                confidence="low",
                confidence_score=0.25,
                warnings=["No matching listings found; relaxed filter suggestions provided."],
                model_version=self.model_version,
                latency_ms=latency_ms,
                trace_id=trace_id,
            )

        return AgentResult[SearchAgentOutput](
            status="ok",
            result=SearchAgentOutput(
                query=query,
                parsed_filters=effective,
                total_matches=total,
                items=items,
                relaxed_suggestions=[],
                used_llm_parser=False,
            ),
            evidence_ids=[item.evidence_id for item in items],
            assumptions=["Listing prices reflect seller asking prices, not transaction prices."],
            confidence="high" if total >= 3 else "medium",
            confidence_score=0.85 if total >= 3 else 0.60,
            warnings=warnings,
            model_version=self.model_version,
            latency_ms=latency_ms,
            trace_id=trace_id,
        )
