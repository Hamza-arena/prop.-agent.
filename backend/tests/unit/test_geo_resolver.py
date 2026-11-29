"""Unit tests for Lahore canonical location hierarchy, alias resolution, and geocoding."""

from app.geo.geocoder import geocode_with_spec, is_within_bounds
from app.geo.resolver import LocationResolver


def test_dha_phase_6_aliases_resolve_to_same_canonical_id() -> None:
    resolver = LocationResolver.from_json()
    r1 = resolver.resolve("DHA Phase 6 Lahore")
    r2 = resolver.resolve("DHA Lahore Phase-VI")
    r3 = resolver.resolve("Defence Phase 6")

    assert r1.canonical_code == "LHR-DHA-P6"
    assert r1.canonical_code == r2.canonical_code == r3.canonical_code
    assert r1.confidence >= 0.90
    assert r1.needs_review is False


def test_society_specific_marla_definition() -> None:
    resolver = LocationResolver.from_json()
    dha = resolver.resolve("DHA Phase 6 Lahore")
    bahria = resolver.resolve("Bahria Town Lahore")
    assert dha.marla_sqft == 272.25
    assert bahria.marla_sqft == 225.0


def test_ambiguous_location_triggers_review_queue() -> None:
    resolver = LocationResolver.from_json()
    res = resolver.resolve("Unknown Housing Colony Xyz")
    assert res.needs_review is True
    assert res.confidence < 0.80


def test_geocoder_validates_lahore_bounds() -> None:
    resolver = LocationResolver.from_json()
    spec = resolver.by_code["LHR-DHA-P6"]
    geo = geocode_with_spec(spec)
    assert geo.latitude is not None
    assert geo.longitude is not None
    assert geo.within_boundary is True
    assert is_within_bounds(24.8607, 67.0011) is False  # Karachi is outside Lahore bounds
