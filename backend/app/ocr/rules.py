"""Completeness and red-flag rules for Document Completeness & Red-Flag Extraction."""

from app.schemas.risk import ExtractedField

EXPECTED_FIELDS: tuple[str, ...] = (
    "owner_name",
    "cnic_number",
    "plot_number",
    "society_name",
    "area",
    "noc_reference",
    "issue_date",
)


def evaluate_document_completeness(
    extracted: list[ExtractedField],
    *,
    injection_detected: bool,
) -> tuple[float, list[str], list[str]]:
    """Compute completeness score, missing fields, and red flags (never claims legal verification)."""
    present = {f.field_name for f in extracted}
    missing = [f for f in EXPECTED_FIELDS if f not in present]
    completeness = round((len(EXPECTED_FIELDS) - len(missing)) / len(EXPECTED_FIELDS), 2)

    red_flags: list[str] = []
    if "noc_reference" in missing:
        red_flags.append("Missing NOC / Allotment reference — needs manual verification.")
    if "owner_name" in missing or "plot_number" in missing:
        red_flags.append("Missing owner name or plot/unit number — incomplete record.")
    if any(f.ocr_confidence < 0.60 for f in extracted):
        red_flags.append("Low OCR confidence on one or more fields — queued for human review.")
    if injection_detected:
        red_flags.append("Document contained instruction-like text that was neutralized.")

    return completeness, missing, red_flags
