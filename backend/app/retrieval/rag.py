"""Citation-grounded RAG retrieval pipeline (hard filters -> hybrid -> rerank -> citations)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import sanitize_untrusted_text
from app.db.models.listings import Property
from app.retrieval.hybrid import hybrid_search
from app.retrieval.query_parser import parse_nl_query_deterministic
from app.retrieval.reranker import RerankCandidate, rerank_candidates
from app.schemas.agents import SearchFilters


@dataclass(slots=True, frozen=True)
class RagCitation:
    """Strict citation reference for a retrieved property."""

    evidence_id: str
    property_id: int
    title: str
    price_formatted: str
    location_name: str
    snippet: str
    score: float
    url: str

    def to_dict(self) -> dict[str, object]:
        return {
            "evidence_id": self.evidence_id,
            "property_id": self.property_id,
            "title": self.title,
            "price_formatted": self.price_formatted,
            "location_name": self.location_name,
            "snippet": self.snippet,
            "score": self.score,
            "url": self.url,
        }


@dataclass(slots=True, frozen=True)
class RagResponse:
    """Grounded RAG output with mandatory citations and injection audit count."""

    answer_text: str
    citations: list[RagCitation]
    total_candidates: int
    insufficient_evidence: bool
    injection_neutralized_count: int
    filters_applied: dict[str, object]


def retrieve_and_ground(
    db: Session,
    *,
    query: str,
    filters: SearchFilters | None = None,
    top_k: int = 5,
) -> RagResponse:
    """Run hard-filtered hybrid retrieval + reranking and build citation-only answer."""
    effective_filters = filters if filters is not None else parse_nl_query_deterministic(query)
    total, items, _ = hybrid_search(
        db,
        query=query,
        filters=effective_filters,
        limit=max(top_k * 4, 20),
        offset=0,
    )
    if not items and filters is None and effective_filters.canonical_code is not None:
        effective_filters = effective_filters.model_copy(update={"canonical_code": None})
        total, items, _ = hybrid_search(
            db,
            query=query,
            filters=effective_filters,
            limit=max(top_k * 4, 20),
            offset=0,
        )
    if not items:
        return RagResponse(
            answer_text=(
                "Insufficient evidence in current verified inventory for this query. "
                "No matching properties were found under the active filters."
            ),
            citations=[],
            total_candidates=0,
            insufficient_evidence=True,
            injection_neutralized_count=0,
            filters_applied=effective_filters.model_dump(exclude_none=True),
        )

    prop_ids = [item.property_id for item in items]
    desc_by_id = {
        row.id: row.description
        for row in db.scalars(select(Property).where(Property.id.in_(prop_ids))).all()
    }

    candidates = [
        RerankCandidate(
            property_id=item.property_id,
            evidence_id=item.evidence_id,
            title=item.title,
            text=f"{item.title}. {desc_by_id.get(item.property_id, '')} {item.location_name}",
            rrf_score=item.relevance_score,
        )
        for item in items
    ]
    reranked = rerank_candidates(query, candidates, top_k=top_k)
    items_by_id = {item.property_id: item for item in items}

    citations: list[RagCitation] = []
    injection_count = 0
    lines: list[str] = []
    for res in reranked:
        if res.injection_detected:
            injection_count += 1
        item = items_by_id[res.property_id]
        clean_title, _ = sanitize_untrusted_text(item.title)
        snippet = res.sanitized_text[:180].strip()
        cit = RagCitation(
            evidence_id=item.evidence_id,
            property_id=item.property_id,
            title=clean_title,
            price_formatted=item.price_formatted,
            location_name=item.location_name,
            snippet=snippet,
            score=res.score,
            url=f"/api/v1/properties/{item.property_id}",
        )
        citations.append(cit)
        lines.append(
            f"- {cit.title} ({cit.location_name}) — {cit.price_formatted} [{cit.evidence_id}]"
        )

    answer_text = (
        f"Found {total} matching listings. Top {len(citations)} grounded results:\n"
        + "\n".join(lines)
    )
    return RagResponse(
        answer_text=answer_text,
        citations=citations,
        total_candidates=total,
        insufficient_evidence=False,
        injection_neutralized_count=injection_count,
        filters_applied=effective_filters.model_dump(exclude_none=True),
    )
