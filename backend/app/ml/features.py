"""Deterministic ML feature engineering for Lahore residential valuation."""

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

FEATURE_NAMES: tuple[str, ...] = (
    "area_sqft",
    "log_area_sqft",
    "bedrooms",
    "bathrooms",
    "is_house",
    "is_plot",
    "is_apartment",
    "latitude",
    "longitude",
    "area_median_ppsf",
)


@dataclass(frozen=True)
class ValuationFeatureRow:
    """Single row of extracted numeric features."""

    property_id: int
    duplicate_cluster_id: str | None
    canonical_code: str
    property_type: str
    observed_ts: float
    target_price_pkr: float
    features: list[float]


def build_feature_vector(
    *,
    area_sqft: float,
    bedrooms: int | None,
    bathrooms: int | None,
    property_type: str,
    latitude: float | None,
    longitude: float | None,
    area_median_ppsf: float,
) -> list[float]:
    """Build deterministic numeric feature vector matching FEATURE_NAMES."""
    safe_area = max(float(area_sqft), 1.0)
    beds = float(bedrooms) if bedrooms is not None else (0.0 if property_type == "plot" else 3.0)
    baths = float(bathrooms) if bathrooms is not None else (0.0 if property_type == "plot" else 3.0)
    lat = float(latitude) if latitude is not None else 31.4697
    lng = float(longitude) if longitude is not None else 74.3461
    return [
        safe_area,
        math.log1p(safe_area),
        beds,
        baths,
        1.0 if property_type == "house" else 0.0,
        1.0 if property_type == "plot" else 0.0,
        1.0 if property_type == "apartment" else 0.0,
        lat,
        lng,
        float(area_median_ppsf),
    ]


def to_numpy_matrix(rows: list[list[float]]) -> Any:
    """Convert feature rows to float64 numpy array."""
    return np.asarray(rows, dtype=np.float64)
