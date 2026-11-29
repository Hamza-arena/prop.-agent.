"""Centralized legal disclaimers, product boundaries, and forbidden-phrase checks."""

import re

DECISION_SUPPORT_DISCLAIMER = (
    "PropAgent AI is a research and decision-support tool, not a licensed property dealer, "
    "lawyer, surveyor, or government verification service."
)

VALUATION_DISCLAIMER = (
    "Valuations are model-based estimates with a range, never a confirmed transaction price."
)

OCR_DISCLAIMER = (
    "Document Completeness & Red-Flag Extraction uses OCR to extract text and cannot prove "
    "legal authenticity, ownership, or absence of encumbrance."
)

INVESTMENT_DISCLAIMER = (
    "Rental yield, ROI, and cash-flow projections are assumption-based estimates, "
    "never guaranteed returns."
)

ANOMALY_DISCLAIMER = (
    "Risk and anomaly scores are investigation signals that need human review, "
    "never a claim of fraud."
)

ASKING_PRICE_LABEL = "Asking price (not a confirmed transaction price)"

ILLUSTRATIVE_DATA_NOTICE = "Illustrative — not real market data"

TAX_RATES_NOTICE = (
    "Rates change by year and province; verify current tax and registration rates before deciding."
)

FORBIDDEN_LEGAL_PHRASES: tuple[str, ...] = (
    "legal verification complete",
    "legally verified",
    "ownership verified",
    "100% safe",
    "guaranteed return",
    "guaranteed roi",
    "confirmed transaction price",
    "proven fraud",
    "government verified",
)


def find_forbidden_phrases(text: str) -> list[str]:
    """Return any forbidden legal or guarantee claims found in text (case-insensitive)."""
    normalized = re.sub(r"\s+", " ", text).strip().lower()
    return [phrase for phrase in FORBIDDEN_LEGAL_PHRASES if phrase in normalized]


def get_standard_disclaimers() -> dict[str, str]:
    """Return all standard product boundary disclaimers for API/UI/report embedding."""
    return {
        "decision_support": DECISION_SUPPORT_DISCLAIMER,
        "valuation": VALUATION_DISCLAIMER,
        "ocr": OCR_DISCLAIMER,
        "investment": INVESTMENT_DISCLAIMER,
        "anomaly": ANOMALY_DISCLAIMER,
        "asking_price": ASKING_PRICE_LABEL,
        "illustrative_data": ILLUSTRATIVE_DATA_NOTICE,
        "tax_rates": TAX_RATES_NOTICE,
    }
