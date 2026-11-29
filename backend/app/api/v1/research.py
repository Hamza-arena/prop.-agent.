"""Multi-agent research endpoints and session history."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import PropAgentOrchestrator
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.db.models.agents import AgentRun, AgentStep, ResearchSession
from app.db.session import get_db
from app.schemas.orchestrator import ResearchRequest, ResearchResponse

router = APIRouter(prefix="/research")


@router.post("", response_model=ResearchResponse)
def start_research(
    payload: ResearchRequest,
    db: Session = Depends(get_db),
) -> ResearchResponse:
    """Execute the LangGraph multi-agent research workflow with audit logging."""
    orchestrator = PropAgentOrchestrator(db)
    return orchestrator.run(payload, trace_id=get_trace_id())


@router.get("/history")
def list_research_history(
    limit: int = 20,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List recent research sessions."""
    sessions = db.scalars(
        select(ResearchSession).order_by(ResearchSession.id.desc()).limit(min(limit, 100))
    ).all()
    return [
        {
            "id": s.id,
            "query_text": s.query_text,
            "intent": s.intent,
            "status": s.status,
            "created_at": s.created_at.isoformat(),
        }
        for s in sessions
    ]


@router.get("/{session_id}")
def get_research_session(session_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return full research session, agent run, and step audit trace."""
    session = db.get(ResearchSession, session_id)
    if session is None:
        raise AppError(code="not_found", message="Research session not found", status_code=404)

    run = db.scalar(select(AgentRun).where(AgentRun.session_id == session.id))
    steps = (
        db.scalars(select(AgentStep).where(AgentStep.agent_run_id == run.id)).all()
        if run
        else []
    )
    return {
        "session_id": session.id,
        "query_text": session.query_text,
        "intent": session.intent,
        "status": session.status,
        "trace_id": run.trace_id if run else None,
        "total_latency_ms": run.total_latency_ms if run else 0,
        "summary": run.final_output.get("summary", "") if run else "",
        "steps": [
            {
                "agent_name": st.agent_name,
                "latency_ms": st.latency_ms,
                "model_version": st.model_version,
                "output": st.output_json,
            }
            for st in steps
        ],
    }
