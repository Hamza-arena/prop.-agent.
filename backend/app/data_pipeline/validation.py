"""Listing validation and completeness scoring."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating a raw listing dictionary."""

    is_valid: bool
    errors: list[str]
    missing_fields: list[str]
    completeness_score: float


REQUIRED_FIELDS = ("title", "price", "area_value", "area_unit", "property_type", "location")
OPTIONAL_QUALITY_FIELDS = ("description", "bedrooms", "bathrooms", "latitude", "longitude")


def validate_raw_listing(payload: dict[str, Any]) -> ValidationResult:
    """Validate required fields, basic ranges, and compute completeness score."""
    errors: list[str] = []
    missing_fields: list[str] = []

    for field in REQUIRED_FIELDS:
        val = payload.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing_fields.append(field)
            errors.append(f"Missing required field: {field}")

    for field in OPTIONAL_QUALITY_FIELDS:
        val = payload.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing_fields.append(field)

    total_fields = len(REQUIRED_FIELDS) + len(OPTIONAL_QUALITY_FIELDS)
    present_count = total_fields - len(missing_fields)
    completeness_score = round(present_count / total_fields, 3)

    return ValidationResult(
        is_valid=(len(errors) == 0),
        errors=errors,
        missing_fields=missing_fields,
        completeness_score=completeness_score,
    )
