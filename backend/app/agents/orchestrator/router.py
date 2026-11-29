"""Intent classification and conditional routing for the Orchestrator."""

import re
from typing import Literal

IntentType = Literal[
    "valuation_only",
    "search_only",
    "investment",
    "full_research",
    "out_of_scope",
]


def classify_intent(query: str, *, property_id: int | None = None) -> IntentType:
    """Classify user query into a routing intent deterministically."""
    lower = query.lower().strip()

    # Out-of-scope chit-chat or non-real-estate requests
    if re.search(r"\b(weather|recipe|cricket|joke|poem|horoscope)\b", lower):
        return "out_of_scope"

    has_val = bool(
        re.search(r"\b(valu|worth|fair\s*value|estimate|price\s*check|qeem?at|andaza)\b", lower)
    )
    has_inv = bool(
        re.search(r"\b(yield|roi|rent|rental|cash\s*flow|invest|payback|munafa|kiraya)\b", lower)
    )
    has_risk = bool(re.search(r"\b(risk|anomaly|red\s*flag|safe|fraud|duplicate|verify)\b", lower))

    if property_id is not None and has_val and not has_inv and not has_risk:
        return "valuation_only"
    if has_val and not has_inv and not has_risk and not re.search(r"\b(find|search|show|list)\b", lower):
        return "valuation_only"
    if has_inv and not has_val and not has_risk:
        return "investment"
    if not has_val and not has_inv and not has_risk:
        return "search_only"
    return "full_research"


def plan_agents_for_intent(intent: IntentType, *, property_id: int | None = None) -> list[str]:
    """Return ordered list of agents to invoke for the classified intent."""
    if intent == "out_of_scope":
        return []
    if intent == "valuation_only":
        return ["valuation"] if property_id is not None else ["search", "valuation"]
    if intent == "search_only":
        return ["search", "recommendation"]
    if intent == "investment":
        return ["search", "investment", "recommendation"]
    # full_research
    return ["search", "valuation", "investment", "risk", "recommendation"]
