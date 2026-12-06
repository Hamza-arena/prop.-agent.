"""RAG evaluation metrics: nDCG@K, MRR, and p95 latency."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.retrieval.rag import retrieve_and_ground
from app.schemas.agents import SearchFilters


@dataclass(slots=True, frozen=True)
class EvalCase:
    """Single labeled retrieval evaluation query."""

    query: str
    relevant_ids: dict[int, int]
    filters: SearchFilters | None = None


@dataclass(slots=True, frozen=True)
class EvalReport:
    """Aggregate RAG retrieval benchmark results."""

    ndcg_at_5: float
    mrr: float
    p95_latency_ms: float
    case_count: int


def ndcg_at_k(ranked_ids: list[int], relevant: dict[int, int], *, k: int = 5) -> float:
    """Compute normalized discounted cumulative gain at cutoff k."""
    if not relevant or k <= 0:
        return 0.0
    dcg = 0.0
    for idx, doc_id in enumerate(ranked_ids[:k]):
        rel = relevant.get(doc_id, 0)
        if rel > 0:
            dcg += (2**rel - 1) / math.log2(idx + 2)

    ideal_rels = sorted((r for r in relevant.values() if r > 0), reverse=True)[:k]
    idcg = sum((2**rel - 1) / math.log2(idx + 2) for idx, rel in enumerate(ideal_rels))
    if idcg == 0.0:
        return 0.0
    return float(dcg / idcg)


def reciprocal_rank(ranked_ids: list[int], relevant: dict[int, int]) -> float:
    """Compute reciprocal rank of the first relevant result."""
    for idx, doc_id in enumerate(ranked_ids):
        if relevant.get(doc_id, 0) > 0:
            return 1.0 / (idx + 1)
    return 0.0


def evaluate_retrieval(
    db: Session,
    cases: list[EvalCase],
    *,
    k: int = 5,
) -> EvalReport:
    """Run retrieval evaluation across labeled cases and compute nDCG@5, MRR, p95."""
    if not cases:
        return EvalReport(ndcg_at_5=0.0, mrr=0.0, p95_latency_ms=0.0, case_count=0)

    ndcgs: list[float] = []
    mrrs: list[float] = []
    latencies_ms: list[float] = []

    for case in cases:
        t0 = time.perf_counter()
        rag_res = retrieve_and_ground(db, query=case.query, filters=case.filters, top_k=k)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        ranked_ids = [c.property_id for c in rag_res.citations]
        ndcgs.append(ndcg_at_k(ranked_ids, case.relevant_ids, k=k))
        mrrs.append(reciprocal_rank(ranked_ids, case.relevant_ids))

    latencies_ms.sort()
    p95_idx = min(len(latencies_ms) - 1, max(0, math.ceil(0.95 * len(latencies_ms)) - 1))
    return EvalReport(
        ndcg_at_5=round(sum(ndcgs) / len(ndcgs), 4),
        mrr=round(sum(mrrs) / len(mrrs), 4),
        p95_latency_ms=round(latencies_ms[p95_idx], 2),
        case_count=len(cases),
    )
