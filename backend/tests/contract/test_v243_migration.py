"""Exercise the additive v2.4.3 migration and its data-safe downgrade guard."""

import os
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[2]


def test_migration_upgrades_and_refuses_to_drop_new_data(monkeypatch: pytest.MonkeyPatch) -> None:
    file_descriptor, raw_database_path = tempfile.mkstemp(prefix="propagent-v243-", suffix=".sqlite")
    os.close(file_descriptor)
    database_path = Path(raw_database_path)
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "app" / "db" / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    engine = None
    try:
        command.upgrade(config, "50078fb30cda")
        engine = create_engine(database_url)
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO roles (id, name, description, created_at) "
                     "VALUES (771, 'phase0-existing-role', 'preservation fixture', '2026-01-01 00:00:00')")
            )
            connection.execute(
                text(
                    "INSERT INTO model_registry "
                    "(id, model_name, version, data_hash, params_json, metrics_json, artifact_path, is_promoted, created_at) "
                    "VALUES (772, 'phase0-existing-model', '1', 'fixture-hash', '{}', '{}', 'fixture.pkl', 0, '2026-01-01 00:00:00')"
                )
            )

        command.upgrade(config, "head")
        with engine.begin() as connection:
            tables = connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
            table_names = {row[0] for row in tables}
            assert {"listings", "media", "property_media", "conversations", "doc_chunks"}.issubset(table_names)
            assert connection.scalar(text("SELECT name FROM roles WHERE id=771")) == "phase0-existing-role"
            assert connection.scalar(
                text("SELECT status FROM model_registry WHERE id=772")
            ) == "registered"
            assert connection.scalar(
                text("SELECT public_safe_metadata FROM model_registry WHERE id=772")
            ) == "{}"
            assert connection.scalar(
                text("SELECT COUNT(*) FROM pragma_table_info('doc_chunks') WHERE name='embedding'")
            ) == 1
            connection.execute(
                text(
                    "INSERT INTO audit_logs (action, resource_type, timestamp, metadata_json) "
                    "VALUES ('fixture', 'migration-test', '2026-01-01 00:00:00', '{}')"
                )
            )
            connection.execute(text("INSERT INTO media (storage_key) VALUES ('phase0-test/object')"))

        with pytest.raises(RuntimeError, match="Refusing downgrade: audit_logs contains 1 rows"):
            command.downgrade(config, "50078fb30cda")

        with engine.begin() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM audit_logs")) == 1
            connection.execute(text("DELETE FROM audit_logs"))

        with pytest.raises(RuntimeError, match="Refusing downgrade: media contains 1 rows"):
            command.downgrade(config, "50078fb30cda")

        with engine.begin() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM media")) == 1
            connection.execute(text("DELETE FROM media WHERE storage_key='phase0-test/object'"))
        command.downgrade(config, "50078fb30cda")
        with engine.begin() as connection:
            assert connection.scalar(
                text("SELECT name FROM roles WHERE id=771")
            ) == "phase0-existing-role"
            assert connection.scalar(
                text("SELECT model_name FROM model_registry WHERE id=772")
            ) == "phase0-existing-model"
            remaining_tables = {
                row[0]
                for row in connection.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                )
            }
            assert not {"listings", "media", "property_media", "conversations", "doc_chunks"} & remaining_tables
    finally:
        if engine is not None:
            engine.dispose()
        database_path.unlink(missing_ok=True)


def test_migration_preserves_and_refuses_unresolved_legacy_saved_property_duplicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    file_descriptor, raw_database_path = tempfile.mkstemp(prefix="propagent-v243-duplicates-", suffix=".sqlite")
    os.close(file_descriptor)
    database_path = Path(raw_database_path)
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "app" / "db" / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    engine = None
    try:
        command.upgrade(config, "50078fb30cda")
        engine = create_engine(database_url)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO saved_properties (id, user_id, property_id, created_at) "
                    "VALUES (810, 81, 91, '2026-01-01 00:00:00'), "
                    "(811, 81, 91, '2026-01-02 00:00:00')"
                )
            )
            assert connection.scalar(
                text("SELECT COUNT(*) FROM saved_properties WHERE user_id=81 AND property_id=91")
            ) == 2

        with pytest.raises(RuntimeError, match="saved_properties already contains duplicate"):
            command.upgrade(config, "head")

        with engine.begin() as connection:
            assert connection.scalar(
                text("SELECT COUNT(*) FROM saved_properties WHERE user_id=81 AND property_id=91")
            ) == 2
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "a243pm000001"
            assert connection.scalar(
                text("SELECT COUNT(*) FROM pragma_table_info('saved_properties') WHERE name='watchlist_id'")
            ) == 0
            assert connection.scalar(
                text("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='conversations'")
            ) == 0
    finally:
        if engine is not None:
            engine.dispose()
        database_path.unlink(missing_ok=True)
