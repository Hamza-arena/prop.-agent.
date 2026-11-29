"""Unit tests for English, Roman Urdu, and Urdu script NL query parser."""

from app.retrieval.query_parser import parse_nl_query_deterministic


def test_roman_urdu_dha_lahore_query() -> None:
    filters = parse_nl_query_deterministic("DHA Lahore mein 2 crore ke andar 10 marla ghar")
    assert filters.property_type == "house"
    assert filters.purpose == "sale"
    assert filters.max_price_pkr == 20_000_000
    assert filters.location_text is not None and "dha" in filters.location_text.lower()
    assert filters.min_area_sqft is not None and filters.max_area_sqft is not None
    assert filters.min_area_sqft <= 2722.5 <= filters.max_area_sqft


def test_english_phase_6_query() -> None:
    filters = parse_nl_query_deterministic("10 marla house in DHA Phase 6 Lahore under 6 crore")
    assert filters.canonical_code == "LHR-DHA-P6"
    assert filters.property_type == "house"
    assert filters.max_price_pkr == 60_000_000


def test_urdu_script_rental_query() -> None:
    filters = parse_nl_query_deterministic("گلبرگ میں فلیٹ کرایہ")
    assert filters.property_type == "apartment"
    assert filters.purpose == "rent"
    assert filters.canonical_code == "LHR-GULBERG-3"
