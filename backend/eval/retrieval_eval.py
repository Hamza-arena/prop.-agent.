"""Golden retrieval evaluation computing Precision@5, Recall@5, nDCG@5, and no-result rate."""

import json
import math
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.search import SearchAgent
from app.db.models.geo import Location
from app.db.models.listings import Property


def _default_golden_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "golden" / "retrieval_golden.json"


def _matches_criteria(prop: Property, loc: Location | None, criteria: dict[str, Any]) -> bool:
    if "canonical_code" in criteria and (not loc or loc.canonical_code != criteria["canonical_code"]):
        return False
    if "society" in criteria and (
        not loc or criteria["society"].lower() not in loc.society.lower()
    ):
        return False
    if "property_type" in criteria and prop.property_type != criteria["property_type"]:
        return False
    if "purpose" in criteria and prop.purpose != criteria["purpose"]:
        return False
    return not ("max_price_pkr" in criteria and prop.price_pkr > int(criteria["max_price_pkr"]))


def _dcg_at_k(relevances: list[int], k: int = 5) -> float:
    return sum(
        rel / math.log2(idx + 2)
        for idx, rel in enumerate(relevances[:k])
    )


def evaluate_retrieval(
    db: Session,
    *,
    golden_path: Path | None = None,
    k: int = 5,
) -> dict[str, Any]:
    """Run SearchAgent against golden queries and report Precision@5, Recall@5, nDCG@5."""
    data = json.loads((golden_path or _default_golden_path()).read_text(encoding="utf-8"))
    queries = data["queries"]

    all_rows = list(
        db.execute(
            select(Property, Location).outerjoin(Location, Property.location_id == Location.id)
        ).all()
    )
    prop_by_id = {p.id: (p, loc) for p, loc in all_rows}
    agent = SearchAgent()

    p_scores: list[float] = []
    r_scores: list[float] = []
    ndcg_scores: list[float] = []
    zero_results = 0
    per_query: list[dict[str, Any]] = []

    for q in queries:
        criteria = q["criteria"]
        relevant_ids = {
            p.id
            for p, loc in all_rows
            if p.is_canonical and _matches_criteria(p, loc, criteria)
        }
        res = agent.run(db, query=q["query"], limit=k)
        returned_ids = [item.property_id for item in (res.result.items if res.result else [])]

        if not returned_ids:
            zero_results += 1

        rels = [
            1
            if (
                pid in relevant_ids
                or (
                    pid in prop_by_id
                    and _matches_criteria(prop_by_id[pid][0], prop_by_id[pid][1], criteria)
                )
            )
            else 0
            for pid in returned_ids
        ]

        hits = sum(rels[:k])
        precision = hits / k
        recall = hits / len(relevant_ids) if relevant_ids else (1.0 if not returned_ids else 0.0)
        ideal_rels = [1] * min(len(relevant_ids), k)
        idcg = _dcg_at_k(ideal_rels, k)
        ndcg = (_dcg_at_k(rels, k) / idcg) if idcg > 0 else 1.0

        p_scores.append(precision)
        r_scores.append(recall)
        ndcg_scores.append(ndcg)
        per_query.append(
            {
                "id": q["id"],
                "query": q["query"],
                "returned": len(returned_ids),
                "relevant_pool": len(relevant_ids),
                "precision_at_5": round(precision, 3),
                "recall_at_5": round(recall, 3),
                "ndcg_at_5": round(ndcg, 3),
            }
        )

    n = max(len(queries), 1)
    return {
        "num_queries": len(queries),
        "precision_at_5": round(sum(p_scores) / n, 4),
        "recall_at_5": round(sum(r_scores) / n, 4),
        "ndcg_at_5": round(sum(ndcg_scores) / n, 4),
        "no_result_rate": round(zero_results / n, 4),
        "queries": per_query,
    }
