# Agent Contracts & Orchestration

## Standard Envelope (`AgentResult[T]`)
Every specialized agent returns `AgentResult[T]` (`backend/app/schemas/agents.py`):
- `status`: `"ok" | "partial" | "failed" | "insufficient_evidence"`
- `result`: Typed Pydantic schema (`SearchAgentOutput`, `ValuationAgentOutput`, `InvestmentAgentOutput`, `RiskAgentOutput`, `RecommendationAgentOutput`)
- `evidence_ids`: Traceable IDs (`prop:<id>`, `model:<version>`, `formula:<id>`, `doc:<id>`)
- `assumptions`: Explicit list of modeling/data assumptions
- `confidence` + `confidence_score`: `"low" | "medium" | "high"` and `0.0–1.0`
- `warnings`: Staleness, low coverage, synthetic data, or partial-failure warnings
- `model_version`, `latency_ms`, `trace_id`

## Conditional Routing (`PropAgentOrchestrator`)
1. `valuation_only`: Invokes `valuation` (and `search` only if no `property_id`). Never invokes `investment` or `risk`.
2. `search_only`: Invokes `search` → `recommendation`.
3. `investment`: Invokes `search` → `investment` → `recommendation`.
4. `full_research`: Invokes `search` → `valuation` → `investment` → `risk` → `recommendation`.
5. `out_of_scope`: Returns boundary message without invoking domain agents.

## Verifier & Conflict Policy
- Blocks forbidden legal/guarantee phrases (`find_forbidden_phrases`).
- Checks numeric claims in synthesized text against tool outputs.
- Requires non-empty `evidence_ids` for recommendations/valuations.
- Surfaces asking-vs-estimate disagreements (>= 20%) as warnings.
- Persists `ResearchSession`, `AgentRun`, and `AgentStep` audit records.
