"""LangGraph Orchestrator coordinating specialized agents with partial-result degradation."""

import hashlib
import json
import re
import time
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.investment import InvestmentAgent
from app.agents.orchestrator.router import IntentType, classify_intent, plan_agents_for_intent
from app.agents.orchestrator.verifier import verify_response
from app.agents.recommendation import RecommendationAgent
from app.agents.risk import RiskAgent
from app.agents.search import SearchAgent
from app.agents.valuation import ValuationAgent
from app.db.models.agents import AgentRun, AgentStep, ResearchSession
from app.schemas.agents import SearchResultItem
from app.schemas.investment import InvestmentAgentOutput, InvestmentInput
from app.schemas.orchestrator import (
    OrchestratorStepTrace,
    RecommendedProperty,
    ResearchRequest,
    ResearchResponse,
)
from app.schemas.valuation import ValuationAgentOutput, ValuationRequest


class OrchestratorState(TypedDict, total=False):
    query: str
    property_id: int | None
    trace_id: str
    intent: IntentType
    planned_agents: list[str]
    agents_invoked: list[str]
    search_items: list[SearchResultItem]
    valuations: dict[int, ValuationAgentOutput]
    investments: dict[int, InvestmentAgentOutput]
    risk_penalties: dict[int, float]
    recommendations: list[RecommendedProperty]
    evidence_ids: list[str]
    warnings: list[str]
    steps: list[OrchestratorStepTrace]
    agent_outputs: dict[str, Any]
    summary: str
    verifier_passed: bool
    verifier_notes: list[str]
    status: str
    confidence: str
    max_price_pkr: int | None


class PropAgentOrchestrator:
    """Coordinated multi-agent orchestrator built on LangGraph."""

    def __init__(
        self,
        db: Session,
        *,
        search_agent: SearchAgent | None = None,
        valuation_agent: ValuationAgent | None = None,
        investment_agent: InvestmentAgent | None = None,
        recommendation_agent: RecommendationAgent | None = None,
        risk_hook: Callable[[Session, list[int], str], tuple[dict[int, float], list[str]]] | None = None,
    ) -> None:
        self.db = db
        self.search_agent = search_agent or SearchAgent()
        self.valuation_agent = valuation_agent or ValuationAgent()
        self.investment_agent = investment_agent or InvestmentAgent()
        self.recommendation_agent = recommendation_agent or RecommendationAgent()
        self.risk_hook = risk_hook or self._default_risk_hook

    @staticmethod
    def _default_risk_hook(
        db: Session, property_ids: list[int], trace_id: str
    ) -> tuple[dict[int, float], list[str]]:
        penalties: dict[int, float] = {}
        warnings: list[str] = []
        agent = RiskAgent()
        for pid in property_ids:
            res = agent.run(db, property_id=pid, trace_id=trace_id, persist_flags=False)
            if res.result:
                penalties[pid] = res.result.overall_risk_score * 0.5
                for sig in res.result.signals:
                    warnings.append(f"Property {pid}: {sig.reason}")
        return penalties, warnings

    def _build_graph(self, request: ResearchRequest) -> Any:
        def parse_intent_node(state: OrchestratorState) -> OrchestratorState:
            intent = classify_intent(state["query"], property_id=state.get("property_id"))
            return {"intent": intent}

        def plan_node(state: OrchestratorState) -> OrchestratorState:
            planned = plan_agents_for_intent(
                state["intent"], property_id=state.get("property_id")
            )
            return {
                "planned_agents": planned,
                "agents_invoked": [],
                "search_items": [],
                "valuations": {},
                "investments": {},
                "risk_penalties": {},
                "recommendations": [],
                "evidence_ids": [],
                "warnings": [],
                "steps": [],
                "agent_outputs": {},
            }

        def execute_agents_node(state: OrchestratorState) -> OrchestratorState:
            planned = state.get("planned_agents", [])
            invoked: list[str] = []
            warnings = list(state.get("warnings", []))
            evidence_ids = list(state.get("evidence_ids", []))
            steps = list(state.get("steps", []))
            agent_outputs = dict(state.get("agent_outputs", {}))
            search_items: list[SearchResultItem] = []
            valuations: dict[int, ValuationAgentOutput] = {}
            investments: dict[int, InvestmentAgentOutput] = {}
            risk_penalties: dict[int, float] = {}
            recommendations: list[RecommendedProperty] = []
            max_price_pkr: int | None = None
            failed_any = False

            # 1. Search Agent
            if "search" in planned:
                invoked.append("search")
                try:
                    s_res = self.search_agent.run(
                        self.db,
                        query=state["query"],
                        limit=5,
                        trace_id=state["trace_id"],
                    )
                    if s_res.result:
                        search_items = s_res.result.items
                        max_price_pkr = s_res.result.parsed_filters.max_price_pkr
                        agent_outputs["search"] = s_res.result.model_dump()
                    evidence_ids.extend(s_res.evidence_ids)
                    warnings.extend(s_res.warnings)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="search",
                            status=s_res.status,
                            latency_ms=s_res.latency_ms,
                            confidence=s_res.confidence,
                            warnings=s_res.warnings,
                            evidence_ids=s_res.evidence_ids,
                        )
                    )
                except Exception as exc:
                    failed_any = True
                    msg = f"Search agent failed: {exc}"
                    warnings.append(msg)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="search",
                            status="failed",
                            latency_ms=0,
                            confidence="low",
                            warnings=[msg],
                        )
                    )

            prop_id = state.get("property_id")
            target_ids: list[int] = (
                [prop_id]
                if prop_id is not None
                else [item.property_id for item in search_items[:3]]
            )

            # 2. Valuation Agent
            if "valuation" in planned and target_ids:
                invoked.append("valuation")
                t0 = time.perf_counter()
                val_ev: list[str] = []
                val_warn: list[str] = []
                try:
                    for pid in target_ids:
                        v_res = self.valuation_agent.run(
                            self.db,
                            request=ValuationRequest(property_id=pid),
                            trace_id=state["trace_id"],
                        )
                        if v_res.result:
                            valuations[pid] = v_res.result
                            # Conflict policy: surface asking vs estimate disagreement
                            if (
                                v_res.result.asking_vs_estimate_pct is not None
                                and abs(v_res.result.asking_vs_estimate_pct) >= 20.0
                            ):
                                val_warn.append(
                                    f"Property {pid}: Asking price differs by "
                                    f"{v_res.result.asking_vs_estimate_pct}% from estimate."
                                )
                        val_ev.extend(v_res.evidence_ids)
                        val_warn.extend(v_res.warnings)
                    agent_outputs["valuation"] = {
                        str(k): v.model_dump() for k, v in valuations.items()
                    }
                    evidence_ids.extend(val_ev)
                    warnings.extend(val_warn)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="valuation",
                            status="ok" if valuations else "insufficient_evidence",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="medium",
                            warnings=val_warn,
                            evidence_ids=val_ev,
                        )
                    )
                except Exception as exc:
                    failed_any = True
                    msg = f"Valuation agent failed: {exc}"
                    warnings.append(msg)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="valuation",
                            status="failed",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="low",
                            warnings=[msg],
                        )
                    )

            # 3. Investment Agent
            if "investment" in planned and target_ids:
                invoked.append("investment")
                t0 = time.perf_counter()
                inv_ev: list[str] = []
                inv_warn: list[str] = []
                try:
                    price_lookup = {item.property_id: item.price_pkr for item in search_items}
                    for pid in target_ids:
                        price = price_lookup.get(pid)
                        if price is None and pid in valuations:
                            price = valuations[pid].asking_price_pkr or valuations[pid].estimate_pkr
                        if price:
                            i_res = self.investment_agent.run(
                                self.db,
                                params=InvestmentInput(property_id=pid, purchase_price_pkr=price),
                                trace_id=state["trace_id"],
                            )
                            if i_res.result:
                                investments[pid] = i_res.result
                            inv_ev.extend(i_res.evidence_ids)
                            inv_warn.extend(i_res.warnings)
                    agent_outputs["investment"] = {
                        str(k): v.model_dump() for k, v in investments.items()
                    }
                    evidence_ids.extend(inv_ev)
                    warnings.extend(inv_warn)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="investment",
                            status="ok" if investments else "insufficient_evidence",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="medium",
                            warnings=inv_warn,
                            evidence_ids=inv_ev,
                        )
                    )
                except Exception as exc:
                    failed_any = True
                    msg = f"Investment agent failed: {exc}"
                    warnings.append(msg)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="investment",
                            status="failed",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="low",
                            warnings=[msg],
                        )
                    )

            # 4. Risk hook (populated in Phase 6 RiskAgent; graceful no-op if None)
            if "risk" in planned and self.risk_hook is not None and target_ids:
                invoked.append("risk")
                t0 = time.perf_counter()
                try:
                    penalties, r_warnings = self.risk_hook(self.db, target_ids, state["trace_id"])
                    risk_penalties.update(penalties)
                    warnings.extend(r_warnings)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="risk",
                            status="ok",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="medium",
                            warnings=r_warnings,
                        )
                    )
                except Exception as exc:
                    failed_any = True
                    msg = f"Risk agent failed: {exc}"
                    warnings.append(msg)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="risk",
                            status="failed",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            confidence="low",
                            warnings=[msg],
                        )
                    )

            # 5. Recommendation Agent
            if "recommendation" in planned and search_items:
                invoked.append("recommendation")
                try:
                    r_res = self.recommendation_agent.run(
                        items=search_items,
                        valuations=valuations,
                        investments=investments,
                        risk_penalties=risk_penalties,
                        priorities=request.priorities,
                        max_budget_pkr=max_price_pkr,
                        trace_id=state["trace_id"],
                    )
                    if r_res.result:
                        recommendations = r_res.result.shortlist
                        agent_outputs["recommendation"] = r_res.result.model_dump()
                    evidence_ids.extend(r_res.evidence_ids)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="recommendation",
                            status=r_res.status,
                            latency_ms=r_res.latency_ms,
                            confidence=r_res.confidence,
                            warnings=r_res.warnings,
                            evidence_ids=r_res.evidence_ids,
                        )
                    )
                except Exception as exc:
                    failed_any = True
                    msg = f"Recommendation agent failed: {exc}"
                    warnings.append(msg)
                    steps.append(
                        OrchestratorStepTrace(
                            agent_name="recommendation",
                            status="failed",
                            latency_ms=0,
                            confidence="low",
                            warnings=[msg],
                        )
                    )

            dedup_ev = list(dict.fromkeys(evidence_ids))
            dedup_warn = list(dict.fromkeys(warnings))
            overall_status = (
                "partial"
                if failed_any and (search_items or valuations or investments)
                else ("failed" if failed_any else ("ok" if dedup_ev or not planned else "insufficient_evidence"))
            )
            return {
                "agents_invoked": invoked,
                "search_items": search_items,
                "valuations": valuations,
                "investments": investments,
                "risk_penalties": risk_penalties,
                "recommendations": recommendations,
                "evidence_ids": dedup_ev,
                "warnings": dedup_warn,
                "steps": steps,
                "agent_outputs": agent_outputs,
                "status": overall_status,
                "max_price_pkr": max_price_pkr,
            }

        def synthesize_and_verify_node(state: OrchestratorState) -> OrchestratorState:
            intent = state["intent"]
            if intent == "out_of_scope":
                return {
                    "summary": (
                        "I am PropAgent AI, a Lahore residential real-estate research assistant. "
                        "Please ask about property search, fair-value estimates, rental yield, or risk signals."
                    ),
                    "confidence": "high",
                    "verifier_passed": True,
                    "verifier_notes": [],
                }

            parts: list[str] = []
            allowed_nums: set[str] = set()

            search_items = state.get("search_items", [])
            if search_items:
                parts.append(f"Found {len(search_items)} top matching canonical listings.")
                allowed_nums.add(str(len(search_items)))

            valuations = state.get("valuations", {})
            for pid, val in valuations.items():
                parts.append(
                    f"Property {pid} fair-value estimate: {val.estimate_formatted} "
                    f"(range {val.low_formatted} to {val.high_formatted})."
                )
                for num in re.findall(r"\d+(?:\.\d+)?", f"{pid} {val.estimate_formatted} {val.low_formatted} {val.high_formatted}"):
                    allowed_nums.add(num)

            investments = state.get("investments", {})
            for pid, inv in investments.items():
                parts.append(
                    f"Property {pid} assumption-based net yield estimate: {inv.net_yield_pct}% "
                    f"(gross {inv.gross_yield_pct}%)."
                )
                for num in (str(pid), str(inv.net_yield_pct), str(inv.gross_yield_pct)):
                    allowed_nums.add(num)

            recs = state.get("recommendations", [])
            if recs:
                top = recs[0]
                parts.append(f"Top ranked shortlist candidate: {top.title} ({top.asking_price_formatted}).")
                for num in re.findall(r"\d+(?:\.\d+)?", f"{top.title} {top.asking_price_formatted}"):
                    allowed_nums.add(num)

            summary = " ".join(parts) if parts else "Insufficient evidence to answer this query."
            try:
                import asyncio
                import threading

                from app.llm.base import LLMMessage
                from app.llm.factory import get_llm_client

                llm = get_llm_client()
                if llm.is_available() and parts:
                    prompt = (
                        f"User query: {state['query']}\n"
                        f"Verified agent findings: {summary}\n"
                        "Rewrite this into a concise, helpful real-estate research summary using ONLY the exact numbers above. "
                        "Never claim guaranteed returns or legal verification."
                    )
                    holder: list[Any] = []

                    def _call_llm() -> None:
                        try:
                            holder.append(
                                asyncio.run(
                                    llm.generate(
                                        [
                                            LLMMessage(
                                                role="system",
                                                content="You are PropAgent AI, a Pakistan real-estate research assistant. Only state verified numbers.",
                                            ),
                                            LLMMessage(role="user", content=prompt),
                                        ],
                                        temperature=0.2,
                                        max_tokens=300,
                                    )
                                )
                            )
                        except Exception:
                            pass

                    t = threading.Thread(target=_call_llm, daemon=True)
                    t.start()
                    t.join(timeout=4.0)
                    if holder:
                        llm_resp = holder[0]
                        if not llm_resp.is_fallback and llm_resp.content.strip():
                            llm_ver = verify_response(
                                summary=llm_resp.content.strip(),
                                allowed_numbers=allowed_nums,
                                evidence_ids=state.get("evidence_ids", []),
                                requires_evidence=bool(search_items or valuations or recs),
                            )
                            if llm_ver.passed:
                                summary = llm_ver.sanitized_summary
            except Exception:
                pass

            ver = verify_response(
                summary=summary,
                allowed_numbers=allowed_nums,
                evidence_ids=state.get("evidence_ids", []),
                requires_evidence=bool(search_items or valuations or recs),
            )
            conf = "low" if state.get("status") in {"partial", "failed", "insufficient_evidence"} else "medium"
            return {
                "summary": ver.sanitized_summary,
                "confidence": conf,
                "verifier_passed": ver.passed,
                "verifier_notes": ver.notes,
            }

        graph = StateGraph(OrchestratorState)
        graph.add_node("parse_intent", parse_intent_node)
        graph.add_node("plan", plan_node)
        graph.add_node("execute_agents", execute_agents_node)
        graph.add_node("verify_and_synthesize", synthesize_and_verify_node)

        graph.set_entry_point("parse_intent")
        graph.add_edge("parse_intent", "plan")
        graph.add_edge("plan", "execute_agents")
        graph.add_edge("execute_agents", "verify_and_synthesize")
        graph.add_edge("verify_and_synthesize", END)
        return graph.compile()

    def run(self, request: ResearchRequest, *, trace_id: str) -> ResearchResponse:
        """Execute the LangGraph orchestrator and persist audit trail."""
        t0 = time.perf_counter()
        session = ResearchSession(query_text=request.query, status="running")
        self.db.add(session)
        self.db.flush()

        compiled = self._build_graph(request)
        final_state: OrchestratorState = compiled.invoke(
            {
                "query": request.query,
                "property_id": request.property_id,
                "trace_id": trace_id,
            }
        )

        total_ms = int((time.perf_counter() - t0) * 1000)
        session.intent = final_state.get("intent", "unknown")
        session.status = final_state.get("status", "ok")

        run_row = AgentRun(
            session_id=session.id,
            trace_id=trace_id,
            status=session.status,
            total_latency_ms=total_ms,
            total_tokens=0,
            estimated_cost_usd=0.0,
            final_output={"summary": final_state.get("summary", "")},
        )
        self.db.add(run_row)
        self.db.flush()

        steps = final_state.get("steps", [])
        for step in steps:
            in_hash = hashlib.sha256(
                json.dumps({"query": request.query, "agent": step.agent_name}).encode("utf-8")
            ).hexdigest()[:16]
            self.db.add(
                AgentStep(
                    agent_run_id=run_row.id,
                    agent_name=step.agent_name,
                    input_hash=in_hash,
                    output_json=step.model_dump(),
                    latency_ms=step.latency_ms,
                    tokens_used=0,
                    cost_usd=0.0,
                    model_version="deterministic-v1",
                )
            )
        self.db.commit()

        return ResearchResponse(
            session_id=session.id,
            trace_id=trace_id,
            intent=final_state.get("intent", "unknown"),
            agents_invoked=final_state.get("agents_invoked", []),
            status=final_state.get("status", "ok"),  # type: ignore[arg-type]
            summary=final_state.get("summary", ""),
            confidence=final_state.get("confidence", "medium"),  # type: ignore[arg-type]
            warnings=final_state.get("warnings", []),
            evidence_ids=final_state.get("evidence_ids", []),
            recommendations=final_state.get("recommendations", []),
            agent_outputs=final_state.get("agent_outputs", {}),
            steps=steps,
            verifier_passed=final_state.get("verifier_passed", True),
            verifier_notes=final_state.get("verifier_notes", []),
        )
