"""Add v2.4.3 source listings and concurrency-safe media attribution."""

import sqlalchemy as sa
from alembic import op

revision = "a243pm000001"
down_revision = "50078fb30cda"
branch_labels = None
depends_on = None
BIG_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        server_version = int(bind.execute(sa.text("SHOW server_version_num")).scalar_one())
        if server_version < 150000:
            raise RuntimeError("v2.4.3 media uniqueness requires PostgreSQL 15 or newer")

    op.create_table(
        "listings",
        sa.Column("id", BIG_ID, primary_key=True),
        sa.Column("property_id", sa.Integer(), nullable=True),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("external_listing_id", sa.String(128), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("asking_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="PKR"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("source_url", sa.String(2048), nullable=True),
        sa.Column(
            "fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("source_id", "external_listing_id", name="uq_listing_source_external"),
    )
    op.create_index("ix_listings_property_id", "listings", ["property_id"])
    op.create_index("ix_listings_source_id", "listings", ["source_id"])

    op.create_table(
        "media",
        sa.Column("id", BIG_ID, primary_key=True),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("checksum", sa.String(128), nullable=True),
        sa.Column("content_type", sa.String(128), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("storage_key", name="uq_media_storage_key"),
        sa.UniqueConstraint("checksum", name="uq_media_checksum"),
    )

    op.create_table(
        "property_media",
        sa.Column("id", BIG_ID, primary_key=True),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("media_id", BIG_ID, nullable=False),
        sa.Column("source_listing_id", BIG_ID, nullable=True),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "role IN ('gallery', 'floor_plan', 'video', '360')", name="ck_property_media_role"
        ),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["source_listing_id"], ["listings.id"], ondelete="SET NULL"
        ),
    )
    op.create_index(
        "uq_pm_property_media_source",
        "property_media",
        ["property_id", "media_id", "source_listing_id"],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )
    op.create_index(
        "uq_pm_one_primary_per_property",
        "property_media",
        ["property_id"],
        unique=True,
        postgresql_where=sa.text("is_primary IS TRUE"),
        sqlite_where=sa.text("is_primary = 1"),
    )
    op.create_index("idx_pm_property_sort", "property_media", ["property_id", "sort_order"])
    op.create_index("idx_pm_media", "property_media", ["media_id"])
    op.create_index(
        "idx_pm_source_listing",
        "property_media",
        ["source_listing_id"],
        postgresql_where=sa.text("source_listing_id IS NOT NULL"),
        sqlite_where=sa.text("source_listing_id IS NOT NULL"),
    )

    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                """
            CREATE OR REPLACE FUNCTION lock_property_media_write()
            RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                v_old_property_id BIGINT;
                v_new_property_id BIGINT;
                v_property_id BIGINT;
            BEGIN
                IF TG_OP IN ('UPDATE', 'DELETE') THEN
                    v_old_property_id := OLD.property_id;
                END IF;
                IF TG_OP IN ('INSERT', 'UPDATE') THEN
                    v_new_property_id := NEW.property_id;
                END IF;
                FOR v_property_id IN
                    SELECT DISTINCT u.pid
                    FROM unnest(ARRAY[v_old_property_id, v_new_property_id]) AS u(pid)
                    WHERE u.pid IS NOT NULL
                    ORDER BY u.pid
                LOOP
                    PERFORM pg_advisory_xact_lock(
                        hashtextextended('property_media:' || v_property_id::TEXT, 0)
                    );
                END LOOP;
                IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
                RETURN NEW;
            END;
            $$;
            """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER trg_property_media_lock_write
                BEFORE INSERT OR UPDATE OR DELETE ON property_media
                FOR EACH ROW EXECUTE FUNCTION lock_property_media_write();
                """
            )
        )
        op.execute(
            sa.text(
                """
            CREATE OR REPLACE FUNCTION assert_property_media_primary()
            RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                v_old_property_id BIGINT;
                v_new_property_id BIGINT;
                v_property_id BIGINT;
                v_checked_ids BIGINT[] := ARRAY[]::BIGINT[];
                v_media_count BIGINT;
                v_primary_count BIGINT;
            BEGIN
                IF TG_OP IN ('UPDATE', 'DELETE') THEN
                    v_old_property_id := OLD.property_id;
                END IF;
                IF TG_OP IN ('INSERT', 'UPDATE') THEN
                    v_new_property_id := NEW.property_id;
                END IF;
                FOREACH v_property_id IN ARRAY ARRAY[v_old_property_id, v_new_property_id]
                LOOP
                    IF v_property_id IS NULL OR v_property_id = ANY(v_checked_ids) THEN
                        CONTINUE;
                    END IF;
                    v_checked_ids := array_append(v_checked_ids, v_property_id);
                    SELECT COUNT(*), COUNT(*) FILTER (WHERE is_primary IS TRUE)
                      INTO v_media_count, v_primary_count
                      FROM property_media WHERE property_id = v_property_id;
                    IF v_media_count > 0 AND v_primary_count <> 1 THEN
                        RAISE EXCEPTION
                            'property_media invariant failed for property_id=%: rows=%, primary_rows=%',
                            v_property_id, v_media_count, v_primary_count
                            USING ERRCODE = '23514';
                    END IF;
                END LOOP;
                RETURN NULL;
            END;
            $$;
            """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE CONSTRAINT TRIGGER trg_property_media_primary_check
                AFTER INSERT OR UPDATE OR DELETE ON property_media
                DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW EXECUTE FUNCTION assert_property_media_primary();
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in ("property_media", "media", "listings"):
        row_count: int = int(
            bind.execute(sa.text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
        )
        if row_count:
            raise RuntimeError(
                f"Refusing downgrade: {table_name} contains {row_count} rows; "
                "archive the new data and write an approved data migration first."
            )
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_property_media_primary_check ON property_media")
        op.execute("DROP TRIGGER IF EXISTS trg_property_media_lock_write ON property_media")
        op.execute("DROP FUNCTION IF EXISTS assert_property_media_primary()")
        op.execute("DROP FUNCTION IF EXISTS lock_property_media_write()")
    op.drop_table("property_media")
    op.drop_table("media")
    op.drop_table("listings")
