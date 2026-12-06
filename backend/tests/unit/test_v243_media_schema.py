"""Checks the additive v2.4.3 listing and media persistence contracts."""

from sqlalchemy import Numeric

import app.db.models  # noqa: F401  # register v2.4.3 models
from app.db.base import Base
from app.db.models.inventory import Listing


def test_listing_asking_price_is_exact_decimal_money() -> None:
    price_type = Listing.__table__.c.asking_price.type
    assert isinstance(price_type, Numeric)
    assert (price_type.precision, price_type.scale) == (14, 2)


def test_property_media_has_role_and_primary_database_invariants() -> None:
    table = Base.metadata.tables["property_media"]
    assert "ck_property_media_role" in {constraint.name for constraint in table.constraints}
    indexes = {index.name: index for index in table.indexes}
    assert indexes["uq_pm_property_media_source"].unique is True
    assert indexes["uq_pm_one_primary_per_property"].unique is True
    assert "is_primary" in str(indexes["uq_pm_one_primary_per_property"].dialect_options["postgresql"]["where"])


def test_media_and_listing_tables_reference_existing_property_model() -> None:
    assert "properties.id" in {
        foreign_key.target_fullname
        for foreign_key in Base.metadata.tables["listings"].c.property_id.foreign_keys
    }
    assert "listings.id" in {
        foreign_key.target_fullname
        for foreign_key in Base.metadata.tables["property_media"].c.source_listing_id.foreign_keys
    }


def test_saved_properties_enforce_watchlist_membership_uniqueness() -> None:
    indexes = {index.name: index for index in Base.metadata.tables["saved_properties"].indexes}
    outside_watchlist = indexes["uq_saved_properties_user_property_no_watchlist"]
    in_watchlist = indexes["uq_saved_properties_user_property_watchlist"]
    assert outside_watchlist.unique is True
    assert {column.name for column in outside_watchlist.columns} == {"user_id", "property_id"}
    assert "IS NULL" in str(outside_watchlist.dialect_options["postgresql"]["where"])
    assert in_watchlist.unique is True
    assert {column.name for column in in_watchlist.columns} == {
        "user_id", "property_id", "watchlist_id"
    }
    assert "IS NOT NULL" in str(in_watchlist.dialect_options["postgresql"]["where"])
