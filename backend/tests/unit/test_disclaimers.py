"""Tests for centralized legal disclaimers and forbidden-phrase detection."""

from app.core.disclaimers import find_forbidden_phrases, get_standard_disclaimers


def test_standard_disclaimers_cover_required_boundaries() -> None:
    disclaimers = get_standard_disclaimers()
    assert "decision-support" in disclaimers["decision_support"].lower()
    assert "estimate" in disclaimers["valuation"].lower()
    assert "cannot prove legal authenticity" in disclaimers["ocr"].lower()
    assert "never guaranteed" in disclaimers["investment"].lower()
    assert "need human review" in disclaimers["anomaly"].lower()
    assert "asking price" in disclaimers["asking_price"].lower()
    assert "illustrative" in disclaimers["illustrative_data"].lower()


def test_find_forbidden_phrases_detects_violations() -> None:
    assert find_forbidden_phrases("Status: Legal Verification Complete!") == [
        "legal verification complete"
    ]
    assert find_forbidden_phrases("This property offers a GUARANTEED ROI.") == [
        "guaranteed roi"
    ]
    assert (
        find_forbidden_phrases(
            "Estimated value is PKR 4.50 Crore (Asking price: PKR 4.80 Crore)."
        )
        == []
    )
