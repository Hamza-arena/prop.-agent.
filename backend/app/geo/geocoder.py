"""Geocoding and boundary validation for Lahore canonical locations."""

from dataclasses import dataclass

from app.geo.resolver import CanonicalLocationSpec

LAHORE_BOUNDS = (31.30, 31.65, 74.10, 74.55)  # min_lat, max_lat, min_lng, max_lng


@dataclass(frozen=True)
class GeocodeResult:
    """Geocoded coordinates with confidence and boundary validation."""

    latitude: float | None
    longitude: float | None
    confidence: float
    within_boundary: bool


def is_within_bounds(
    lat: float,
    lng: float,
    bounds: tuple[float, float, float, float] = LAHORE_BOUNDS,
) -> bool:
    """Check if coordinates fall within (min_lat, max_lat, min_lng, max_lng)."""
    min_lat, max_lat, min_lng, max_lng = bounds
    return min_lat <= lat <= max_lat and min_lng <= lng <= max_lng


def geocode_with_spec(
    spec: CanonicalLocationSpec | None,
    *,
    provided_lat: float | None = None,
    provided_lng: float | None = None,
) -> GeocodeResult:
    """Validate provided coordinates or fall back to canonical society centroid."""
    if provided_lat is not None and provided_lng is not None:
        bounds = spec.bbox if spec is not None else LAHORE_BOUNDS
        in_society = is_within_bounds(provided_lat, provided_lng, bounds)
        in_city = is_within_bounds(provided_lat, provided_lng, LAHORE_BOUNDS)
        return GeocodeResult(
            latitude=provided_lat,
            longitude=provided_lng,
            confidence=0.95 if in_society else (0.50 if in_city else 0.10),
            within_boundary=in_city,
        )

    if spec is not None:
        return GeocodeResult(
            latitude=spec.latitude,
            longitude=spec.longitude,
            confidence=0.75,
            within_boundary=is_within_bounds(spec.latitude, spec.longitude, LAHORE_BOUNDS),
        )

    return GeocodeResult(latitude=None, longitude=None, confidence=0.0, within_boundary=False)
