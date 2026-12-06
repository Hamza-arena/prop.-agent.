"""Characterize the pre-existing image table before adding canonical media tables."""

import app.db.models  # noqa: F401  # register the full declarative metadata
from app.db.base import Base


def test_legacy_property_images_columns_and_cascade_remain_stable() -> None:
    table = Base.metadata.tables["property_images"]
    assert set(table.columns.keys()) == {
        "id",
        "property_id",
        "storage_key",
        "caption",
        "sort_order",
        "created_at",
    }
    property_id = table.c.property_id
    assert any(fk.target_fullname == "properties.id" and fk.ondelete == "CASCADE" for fk in property_id.foreign_keys)


def test_preexisting_research_report_and_saved_property_columns_are_pinned() -> None:
    expected = {
        "agent_runs": {"id", "session_id", "trace_id", "status", "final_output", "created_at"},
        "reports": {"id", "user_id", "owner_user_id", "session_id", "title", "storage_path", "created_at"},
        "saved_properties": {"id", "user_id", "property_id", "notes", "created_at"},
        "model_registry": {"id", "model_name", "version", "data_hash", "metrics_json", "artifact_path", "created_at"},
    }
    for table_name, expected_columns in expected.items():
        assert expected_columns.issubset(Base.metadata.tables[table_name].columns.keys())
