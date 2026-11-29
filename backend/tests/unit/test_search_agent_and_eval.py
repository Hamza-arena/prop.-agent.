"""Integration tests for SearchAgent and golden retrieval evaluation."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.agents.search import SearchAgent
from app.data_pipeline.seed import seed_database
from app.db.base import Base
from eval.retrieval_eval import evaluate_retrieval


def _make_seeded_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = factory()
    seed_database(db, count=600, seed=42)
    return db


def test_search_agent_roman_urdu_and_zero_results_relaxation() -> None:
    db = _make_seeded_session()
    try:
        agent = SearchAgent()
        res = agent.run(
            db,
            query="10 marla house in DHA Phase 6 Lahore under 8 crore",
            limit=10,
            trace_id="t-search-1",
        )
        assert res.status == "ok"
        assert res.result is not None
        assert res.result.total_matches >= 1
        assert len(res.evidence_ids) >= 1

        # Zero results triggers relaxed filter suggestions
        empty_res = agent.run(
            db,
            query="10 marla house in DHA Phase 6 Lahore under 5 lakh",
            limit=10,
            trace_id="t-search-2",
        )
        assert empty_res.status == "insufficient_evidence"
        assert empty_res.result is not None
        assert len(empty_res.result.relaxed_suggestions) >= 1
    finally:
        db.close()


def test_retrieval_eval_reports_metrics() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = factory()
    seed_database(db, count=1500, seed=42)
    try:
        report = evaluate_retrieval(db)
        assert report["num_queries"] == 8
        assert 0.0 <= report["ndcg_at_5"] <= 1.0
        assert report["precision_at_5"] >= 0.60
        assert report["ndcg_at_5"] >= 0.70
    finally:
        db.close()
