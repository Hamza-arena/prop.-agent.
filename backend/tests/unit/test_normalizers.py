"""Unit tests for Pakistan-specific PKR, area, and property-type normalizers."""

import pytest

from app.data_pipeline.normalizers import (
    format_pkr,
    normalize_area_sqft,
    normalize_property_type,
    parse_optional_int,
    parse_pkr_amount,
)


def test_parse_pkr_amount_variants() -> None:
    assert parse_pkr_amount(20_000_000) == 20_000_000
    assert parse_pkr_amount("20,000,000") == 20_000_000
    assert parse_pkr_amount("2 crore") == 20_000_000
    assert parse_pkr_amount("2.5 cr") == 25_000_000
    assert parse_pkr_amount("85 lakh") == 8_500_000
    assert parse_pkr_amount("85 lac") == 8_500_000
    assert parse_pkr_amount("PKR 1.75 Crore") == 17_500_000


def test_parse_pkr_amount_invalid() -> None:
    with pytest.raises(ValueError):
        parse_pkr_amount(-100)
    with pytest.raises(ValueError):
        parse_pkr_amount("abc")


def test_format_pkr() -> None:
    assert format_pkr(54_000_000) == "PKR 5.40 Crore"
    assert format_pkr(8_500_000) == "PKR 85.00 Lakh"
    assert format_pkr(75_000) == "PKR 75,000"


def test_normalize_area_sqft_with_society_conversion() -> None:
    sqft_dha, val, unit = normalize_area_sqft(10, "marla", marla_sqft=272.25)
    assert sqft_dha == 2722.5
    assert val == 10.0
    assert unit == "marla"

    sqft_bahria, _, _ = normalize_area_sqft("10 marla", marla_sqft=225.0)
    assert sqft_bahria == 2250.0

    sqft_kanal, _, k_unit = normalize_area_sqft(1, "kanal", marla_sqft=272.25)
    assert sqft_kanal == 5445.0
    assert k_unit == "kanal"

    sqft_yd, _, y_unit = normalize_area_sqft(500, "sqyd")
    assert sqft_yd == 4500.0
    assert y_unit == "sqyd"


def test_normalize_property_type_and_int() -> None:
    assert normalize_property_type("ghar") == "house"
    assert normalize_property_type("Flat") == "apartment"
    assert normalize_property_type("Residential Plot") == "plot"
    assert parse_optional_int("5 beds") == 5
    assert parse_optional_int(None) is None
