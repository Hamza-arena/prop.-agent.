"""Reranker for hybrid retrieval candidates with prompt-injection sanitization."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.security import sanitize_untrusted_text
from app.retrieval.query_parser import _preprocess_urdu_and_roman


@dataclass(slots=True, frozen=True)
class RerankCandidate:
    """Single retrieval candidate passed into the reranker."""

    property_id: int
    evidence_id: str
    title: str
    text: str
    rrf_score: float


@dataclass(slots=True, frozen=True)
class RerankResult:
    """Reranked candidate with sanitized snippet and injection flag."""

    property_id: int
    evidence_id: str
    score: float
    sanitized_text: str
    injection_detected: bool


def _tokenize(text: str) -> list[str]:
    norm = _preprocess_urdu_and_roman(text).lower()
    return re.findall(r"[\w\u0600-\u06FF]+", norm)


def rerank_candidates(
    query: str,
    candidates: list[RerankCandidate],
    *,
    top_k: int = 10,
) -> list[RerankResult]:
    """Rerank candidates using cross-feature lexical/phrase scoring + RRF prior.

    Treats all retrieved text as untrusted data by running `sanitize_untrusted_text`.
    Designed to mirror `bge-reranker-base` cross-encoder scoring offline without
    external model downloads.
    """
    if not candidates:
        return []

    q_norm = _preprocess_urdu_and_roman(query).lower().strip()
    q_tokens = _tokenize(query)
    q_set = set(q_tokens)
    q_bigrams = {
        f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)
    }

    scored: list[RerankResult] = []
    for cand in candidates:
        clean_title, inj_title = sanitize_untrusted_text(cand.title)
        clean_text, inj_body = sanitize_untrusted_text(cand.text)
        injection_detected = inj_title or inj_body

        title_tokens = set(_tokenize(clean_title))
        doc_tokens = _tokenize(f"{clean_title} {clean_text}")
        doc_set = set(doc_tokens)
        doc_bigrams = {
            f"{doc_tokens[i]} {doc_tokens[i + 1]}" for i in range(len(doc_tokens) - 1)
        }

        if not q_set:
            score = cand.rrf_score
        else:
            token_cov = len(q_set & doc_set) / len(q_set)
            title_cov = len(q_set & title_tokens) / len(q_set)
            bigram_cov = (len(q_bigrams & doc_bigrams) / len(q_bigrams)) if q_bigrams else 0.0
            exact_phrase = 1.0 if (q_norm and q_norm in clean_title.lower()) else 0.0
            # Weighted cross-feature score + RRF tie-breaker
            score = (
                0.40 * token_cov
                + 0.30 * title_cov
                + 0.15 * bigram_cov
                + 0.15 * exact_phrase
                + min(cand.rrf_score, 1.0) * 0.25
            )

        scored.append(
            RerankResult(
                property_id=cand.property_id,
                evidence_id=cand.evidence_id,
                score=round(score, 6),
                sanitized_text=clean_text,
                injection_detected=injection_detected,
            )
        )

    scored.sort(key=lambda r: (r.score, -r.property_id), reverse=True)
    return scored[:top_k]
