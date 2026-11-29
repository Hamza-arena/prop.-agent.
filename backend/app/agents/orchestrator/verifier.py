"""Output Verifier and Conflict Policy for the Orchestrator."""

import re
from dataclasses import dataclass

from app.core.disclaimers import find_forbidden_phrases


@dataclass(frozen=True)
class VerificationResult:
    """Result of verifying synthesized text and evidence."""

    passed: bool
    notes: list[str]
    sanitized_summary: str


_NUMBER_PATTERN = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?\b")


def verify_response(
    *,
    summary: str,
    allowed_numbers: set[str],
    evidence_ids: list[str],
    requires_evidence: bool,
) -> VerificationResult:
    """Verify (a) no forbidden legal claims, (b) evidence presence, (c) numbers map to tools."""
    notes: list[str] = []
    passed = True
    cleaned = summary

    forbidden = find_forbidden_phrases(cleaned)
    if forbidden:
        passed = False
        notes.append(f"Blocked forbidden legal/guarantee phrases: {', '.join(forbidden)}")
        for phrase in forbidden:
            cleaned = re.sub(re.escape(phrase), "[REDACTED_CLAIM]", cleaned, flags=re.IGNORECASE)

    if requires_evidence and not evidence_ids:
        passed = False
        notes.append("No supporting evidence_ids found for recommendation/valuation.")

    # Check numeric claims in summary against numbers produced by deterministic tools
    found_nums = _NUMBER_PATTERN.findall(cleaned)
    unsupported: list[str] = []
    for num in found_nums:
        norm_num = num.replace(",", "")
        if (
            norm_num not in allowed_numbers
            and num not in allowed_numbers
            and norm_num not in {"0", "1", "2", "3", "4", "5", "10"}
        ):
            unsupported.append(num)

    if unsupported:
        passed = False
        notes.append(f"Unsupported numeric claims detected: {', '.join(unsupported[:5])}")

    return VerificationResult(passed=passed, notes=notes, sanitized_summary=cleaned)
