"""Tests for LangGraph Orchestrator, Verifier, conditional routing, and RecommendationAgent."""

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.agents.orchestrator import PropAgentOrchestrator
from app.agents.orchestrator.verifier import verify_response
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from app.db.models.agents import AgentRun, AgentStep, ResearchSession
from app.db.models.listings import Property
from app.ml.training import train_valuation_models
from app.schemas.orchestrator import ResearchRequest


def _make_seeded_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = factory()
    seed_database(db, count=400, seed=42)
    train_valuation_models(db, save_artifact=True)
    db.commit()
    return db


def test_valuation_only_routing_skips_investment_and_risk() -> None:
    db = _make_seeded_session()
    try:
        prop = db.scalar(select(Property).where(Property.purpose == "sale"))
        assert prop is not None

        orch = PropAgentOrchestrator(db)
        res = orch.run(
            ResearchRequest(query="What is the fair value estimate of this house?", property_id=prop.id),
            trace_id="t-orch-val",
        )
        assert res.intent == "valuation_only"
        assert res.agents_invoked == ["valuation"]
        assert "investment" not in res.agents_invoked
        assert "risk" not in res.agents_invoked
        assert res.verifier_passed is True
        assert db.scalar(select(func.count(ResearchSession.id))) == 1
        assert db.scalar(select(func.count(AgentRun.id))) == 1
        assert db.scalar(select(func.count(AgentStep.id))) == 1
    finally:
        db.close()


def test_mid_run_agent_failure_returns_partial_result_with_warning() -> None:
    db = _make_seeded_session()
    try:
        class BrokenInvestmentAgent:
            def run(self, *_args: object, **_kwargs: object) -> None:
                raise RuntimeError("Simulated investment engine crash")

        orch = PropAgentOrchestrator(db, investment_agent=BrokenInvestmentAgent())  # type: ignore[arg-type]
        res = orch.run(
            ResearchRequest(query="Find 10 marla house in DHA Phase 6 with rental yield and valuation"),
            trace_id="t-orch-partial",
        )
        assert res.status == "partial"
        assert any("Investment agent failed" in w for w in res.warnings)
        assert len(res.recommendations) >= 1
    finally:
        db.close()


def test_verifier_blocks_forbidden_claims_and_unsupported_numbers() -> None:
    res = verify_response(
        summary="Legal Verification Complete! Guaranteed ROI of 99.5%.",
        allowed_numbers={"10"},
        evidence_ids=[],
        requires_evidence=True,
    )
    assert res.passed is False
    assert "[REDACTED_CLAIM]" in res.sanitized_summary
    assert any("Blocked forbidden" in n for n in res.notes)
    assert any("Unsupported numeric" in n for n in res.notes)
    assert any("No supporting evidence_ids" in n for n in res.notes)
