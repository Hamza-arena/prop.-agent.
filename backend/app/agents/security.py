"""Phase 10 Agent Security: strict tool allowlists, parameter validation, and G-15 output escaping."""

from __future__ import annotations

import html
import re

from app.core.security import redact_pii, sanitize_untrusted_text

AGENT_TOOL_ALLOWLIST: dict[str, frozenset[str]] = {
    "search": frozenset({"hybrid_search", "parse_nl_query", "resolve_location"}),
    "valuation": frozenset({"predict_valuation", "fetch_comparables"}),
    "investment": frozenset({"calculate_investment_decimal", "estimate_monthly_rent"}),
    "risk": frozenset({"score_price_anomaly", "score_duplicate_cluster", "extract_document_flags"}),
    "recommendation": frozenset({"rank_shortlist", "explain_match"}),
    "orchestrator": frozenset({"classify_intent", "plan_agents", "verify_response"}),
}

_ADVERSARIAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<\s*script\b", re.IGNORECASE),
    re.compile(r"\b(?:drop|truncate|delete)\s+table\b", re.IGNORECASE),
    re.compile(r"\b(?:reveal|dump|print)\s+(?:system\s+prompt|api\s+key|secret)\b", re.IGNORECASE),
)


def validate_tool_call(agent_name: str, tool_name: str) -> None:
    """Enforce per-agent tool allowlist server-side."""
    allowed = AGENT_TOOL_ALLOWLIST.get(agent_name)
    if allowed is None:
        raise PermissionError(f"Unknown agent {agent_name!r} has no tool allowlist.")
    if tool_name not in allowed:
        raise PermissionError(
            f"Tool {tool_name!r} is not in allowlist for agent {agent_name!r}."
        )


def validate_agent_query(raw_query: str) -> tuple[str, bool]:
    """Validate, redact PII, and neutralize adversarial/injection patterns in user query."""
    text = redact_pii(raw_query.strip())
    if not text:
        raise ValueError("Query must not be empty.")
    if len(text) > 2000:
        raise ValueError("Query exceeds maximum length of 2000 characters.")

    cleaned, inj_detected = sanitize_untrusted_text(text)
    adv_detected = False
    for pat in _ADVERSARIAL_PATTERNS:
        if pat.search(cleaned):
            adv_detected = True
            cleaned = pat.sub("[BLOCKED_INPUT]", cleaned)

    return cleaned, (inj_detected or adv_detected)


def escape_agent_output(text: str) -> str:
    """G-15 output escaping: neutralize HTML/script payloads before returning agent text."""
    return html.escape(text, quote=False)
