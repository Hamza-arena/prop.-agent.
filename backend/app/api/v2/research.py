"""FastAPI v2.4.3 Multi-Agent Research Orchestrator router."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from sqlalchemy.orm import Session

from app.agents.orchestrator.graph import PropAgentOrchestrator
from app.agents.security import escape_agent_output, validate_agent_query, validate_tool_call
from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import StrictRequest
from app.contracts.responses import StrictResponse
from app.schemas.orchestrator import ResearchRequest

router = APIRouter(prefix="/api/v1", tags=["Multi-Agent Research"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


class AgentResearchHttpRequest(StrictRequest):
    query: str = Field(min_length=1, max_length=2000)
    max_price_pkr: int | None = Field(default=None, gt=0)
    top_k: int = Field(default=3, ge=1, le=10)


class AgentResearchHttpResponse(StrictResponse):
    trace_id: str
    intent: str
    status: str
    agents_invoked: list[str]
    evidence_ids: list[str]
    summary: str
    verifier_passed: bool
    latency_ms: float


@router.post("/research", response_model=AgentResearchHttpResponse)
def run_multi_agent_research(
    payload: AgentResearchHttpRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AgentResearchHttpResponse:
    """Execute LangGraph multi-agent research with strict allowlists, verification, and escaping."""
    assert principal.user.id > 0
    validate_tool_call("orchestrator", "classify_intent")
    try:
        clean_query, _flagged = validate_agent_query(payload.query)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    trace_id = str(getattr(request.state, "trace_id", uuid.uuid4()))
    req = ResearchRequest(query=clean_query)
    t0 = time.perf_counter()
    orch = PropAgentOrchestrator(db)
    res = orch.run(req, trace_id=trace_id)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return AgentResearchHttpResponse(
        trace_id=res.trace_id,
        intent=res.intent,
        status=res.status,
        agents_invoked=res.agents_invoked,
        evidence_ids=res.evidence_ids,
        summary=escape_agent_output(res.summary),
        verifier_passed=res.verifier_passed,
        latency_ms=elapsed_ms,
    )
