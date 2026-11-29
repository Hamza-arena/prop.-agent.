"""Document field extraction with per-field OCR confidence and prompt-injection defense."""

import re

from app.core.security import redact_pii, sanitize_untrusted_text
from app.schemas.risk import ExtractedField

_FIELD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("owner_name", re.compile(r"(?:owner|allottee|name)\s*[:\-]\s*([^\n\r]+)", re.IGNORECASE)),
    ("cnic_number", re.compile(r"\b(\d{5}-\d{7}-\d)\b")),
    ("plot_number", re.compile(r"(?:plot|house|unit)\s*(?:no\.?|number|#)?\s*[:\-]?\s*([A-Z0-9\-/]+)", re.IGNORECASE)),
    ("society_name", re.compile(r"(?:society|housing|scheme|dha|bahria)\s*[:\-]?\s*([^\n\r,]+)", re.IGNORECASE)),
    ("area", re.compile(r"\b([0-9]+(?:\.[0-9]+)?\s*(?:marla|kanal|sq\.?\s*ft|sqft))\b", re.IGNORECASE)),
    ("noc_reference", re.compile(r"(?:noc|allotment|registry)\s*(?:no\.?|ref|#)?\s*[:\-]\s*([A-Z0-9\-/]+)", re.IGNORECASE)),
    ("issue_date", re.compile(r"(?:date|issued)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", re.IGNORECASE)),
)


def extract_document_fields(
    raw_text: str,
    *,
    base_confidence: float,
) -> tuple[list[ExtractedField], bool]:
    """Sanitize untrusted OCR text and extract key document fields with confidence."""
    sanitized, injection_detected = sanitize_untrusted_text(raw_text)
    extracted: list[ExtractedField] = []

    for field_name, pattern in _FIELD_PATTERNS:
        match = pattern.search(sanitized)
        if match:
            val = match.group(1).strip()
            if field_name == "cnic_number":
                val = redact_pii(val)
            conf = round(min(0.98, max(0.30, base_confidence)), 2)
            extracted.append(
                ExtractedField(
                    field_name=field_name,
                    field_value=val[:200],
                    ocr_confidence=conf,
                )
            )
    return extracted, injection_detected
