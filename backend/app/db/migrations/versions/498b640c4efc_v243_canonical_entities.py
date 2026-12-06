"""v243 canonical entities

Revision ID: 498b640c4efc
Revises: a243pm000001
Create Date: 2026-12-06 22:07:39.932264
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = '498b640c4efc'
down_revision: str | None = 'a243pm000001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _assert_saved_property_precondition() -> None:
    bind = op.get_bind()
    duplicate = bind.execute(
        sa.text(
            """
            SELECT user_id, property_id, COUNT(*) AS row_count
            FROM saved_properties
            GROUP BY user_id, property_id
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()
    if duplicate is not None:
        raise RuntimeError(
            "Refusing v2.4.3 migration: saved_properties already contains duplicate "
            f"(user_id={duplicate.user_id}, property_id={duplicate.property_id}) rows "
            f"(count={duplicate.row_count}). Resolve them with an approved data migration first."
        )


def upgrade() -> None:
    _assert_saved_property_precondition()
    op.create_table('data_runs',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('run_type', sa.String(length=48), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('summary', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=True),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['source_id'], ['data_sources.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_data_runs_source_id'), 'data_runs', ['source_id'], unique=False)
    op.create_table('audit_logs',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('actor_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=100), nullable=False),
    sa.Column('resource_type', sa.String(length=64), nullable=False),
    sa.Column('resource_id', sa.String(length=128), nullable=True),
    sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
    sa.Column('metadata_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_actor_id'), 'audit_logs', ['actor_id'], unique=False)
    op.create_table('conversations',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=True),
    sa.Column('context_summary', sa.Text(), nullable=True),
    sa.Column('memory_enabled', sa.Boolean(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_conversations_user_id'), 'conversations', ['user_id'], unique=False)
    op.create_table('search_history',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('query_text', sa.Text(), nullable=True),
    sa.Column('filters_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.Column('result_count', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_search_history_user_id'), 'search_history', ['user_id'], unique=False)
    op.create_table('user_preferences',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('preferred_city_id', sa.Integer(), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('area_unit', sa.String(length=24), nullable=False),
    sa.Column('language', sa.String(length=16), nullable=False),
    sa.Column('persona_preferences', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.Column('memory_global_enabled', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['preferred_city_id'], ['cities.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', name='uq_user_preferences_user')
    )
    op.create_index(op.f('ix_user_preferences_user_id'), 'user_preferences', ['user_id'], unique=False)
    op.create_table('user_roles',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'role_id', name='uq_user_roles_user_role')
    )
    op.create_index(op.f('ix_user_roles_role_id'), 'user_roles', ['role_id'], unique=False)
    op.create_index(op.f('ix_user_roles_user_id'), 'user_roles', ['user_id'], unique=False)
    op.create_table('watchlists',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=128), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'name', name='uq_watchlists_user_name')
    )
    op.create_index(op.f('ix_watchlists_user_id'), 'watchlists', ['user_id'], unique=False)
    op.create_table('memory_entries',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('conversation_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('encrypted_content', sa.LargeBinary(), nullable=False),
    sa.Column('memory_type', sa.String(length=48), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_memory_entries_conversation_id'), 'memory_entries', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_memory_entries_user_id'), 'memory_entries', ['user_id'], unique=False)
    op.create_table('messages',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('conversation_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('role', sa.String(length=24), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('structured_payload', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_messages_conversation_created', 'messages', ['conversation_id', 'created_at'], unique=False)
    op.create_table('agent_tasks',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('agent_run_id', sa.Integer(), nullable=False),
    sa.Column('agent_name', sa.String(length=64), nullable=False),
    sa.Column('input_ref', sa.String(length=512), nullable=True),
    sa.Column('output_ref', sa.String(length=512), nullable=True),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['agent_run_id'], ['agent_runs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_agent_tasks_agent_run_id'), 'agent_tasks', ['agent_run_id'], unique=False)
    op.create_table('chat_feedback',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('message_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('trace_id', sa.String(length=64), nullable=False),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('rating IN (-1, 0, 1)', name='ck_chat_feedback_rating'),
    sa.ForeignKeyConstraint(['message_id'], ['messages.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'message_id', name='uq_chat_feedback_user_message')
    )
    op.create_index(op.f('ix_chat_feedback_trace_id'), 'chat_feedback', ['trace_id'], unique=False)
    op.create_index(op.f('ix_chat_feedback_user_id'), 'chat_feedback', ['user_id'], unique=False)
    op.create_table('investment_analyses',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('scenario_name', sa.String(length=128), nullable=False),
    sa.Column('input_assumptions', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.Column('output_metrics', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_investment_analyses_property_id'), 'investment_analyses', ['property_id'], unique=False)
    op.create_index(op.f('ix_investment_analyses_user_id'), 'investment_analyses', ['user_id'], unique=False)
    op.create_table('report_versions',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('report_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('payload_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('report_id', 'version', name='uq_report_versions_report_version')
    )
    op.create_index(op.f('ix_report_versions_report_id'), 'report_versions', ['report_id'], unique=False)
    op.create_table('agent_executions',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('agent_run_id', sa.Integer(), nullable=False),
    sa.Column('agent_task_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('agent_name', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('input_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=True),
    sa.Column('output_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=True),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['agent_run_id'], ['agent_runs.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['agent_task_id'], ['agent_tasks.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_agent_executions_run_created', 'agent_executions', ['agent_run_id', 'created_at'], unique=False)
    op.create_table('deletion_jobs',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('retention_policy_version', sa.String(length=64), nullable=True),
    sa.Column('estimated_purge_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('purged_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('backup_purge_status', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_deletion_jobs_document_id'), 'deletion_jobs', ['document_id'], unique=False)
    op.create_index('ix_deletion_jobs_status_created', 'deletion_jobs', ['status', 'created_at'], unique=False)
    op.create_index(op.f('ix_deletion_jobs_user_id'), 'deletion_jobs', ['user_id'], unique=False)
    op.create_table('doc_chunks',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('chunk_index', sa.Integer(), nullable=False),
    sa.Column('chunk_text', sa.Text(), nullable=False),
    sa.Column('embedding', Vector(1024).with_variant(sa.Text(), "sqlite"), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('document_id', 'chunk_index', name='uq_doc_chunks_document_index')
    )
    op.create_index(op.f('ix_doc_chunks_document_id'), 'doc_chunks', ['document_id'], unique=False)
    if op.get_bind().dialect.name == 'postgresql':
        op.create_index('ix_doc_chunks_embedding_hnsw', 'doc_chunks', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_table('document_access_logs',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('actor_user_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('access_scope', sa.String(length=32), nullable=False),
    sa.Column('case_reference', sa.String(length=128), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_document_access_logs_document_time', 'document_access_logs', ['document_id', 'created_at'], unique=False)
    op.create_table('property_price_history',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('listing_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('observed_price', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('source_event_id', sa.String(length=128), nullable=True),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_property_price_history_listing_observed', 'property_price_history', ['listing_id', 'observed_at'], unique=False)
    op.create_table('risk_findings',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=True),
    sa.Column('listing_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.Column('finding_type', sa.String(length=64), nullable=False),
    sa.Column('severity', sa.String(length=24), nullable=False),
    sa.Column('score', sa.Double(), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('score >= 0 AND score <= 1', name='ck_risk_findings_score_range'),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_risk_findings_document_id'), 'risk_findings', ['document_id'], unique=False)
    op.create_index(op.f('ix_risk_findings_listing_id'), 'risk_findings', ['listing_id'], unique=False)
    op.create_index(op.f('ix_risk_findings_property_id'), 'risk_findings', ['property_id'], unique=False)
    op.create_table('deletion_job_artifacts',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('deletion_job_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('artifact_type', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('manifest_reference', sa.String(length=512), nullable=True),
    sa.Column('worker_job_id', sa.String(length=128), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('metadata_json', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=False),
    sa.ForeignKeyConstraint(['deletion_job_id'], ['deletion_jobs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('deletion_job_id', 'artifact_type', name='uq_deletion_job_artifact_type')
    )
    op.create_index(op.f('ix_deletion_job_artifacts_deletion_job_id'), 'deletion_job_artifacts', ['deletion_job_id'], unique=False)
    op.create_table('document_field_corrections',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('extraction_id', sa.Integer(), nullable=True),
    sa.Column('actor_user_id', sa.Integer(), nullable=True),
    sa.Column('field_name', sa.String(length=100), nullable=False),
    sa.Column('previous_value_ciphertext', sa.LargeBinary(), nullable=True),
    sa.Column('corrected_value_ciphertext', sa.LargeBinary(), nullable=False),
    sa.Column('correction_reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['extraction_id'], ['document_extractions.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_document_field_corrections_document_id'), 'document_field_corrections', ['document_id'], unique=False)
    # Existing rows are preserved. The new metadata fields receive explicit defaults.
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("conversation_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
        batch.create_foreign_key(
            "fk_agent_runs_conversation_id_conversations",
            "conversations", ["conversation_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_agent_runs_conversation_id", ["conversation_id"])

    with op.batch_alter_table("document_extractions") as batch:
        batch.add_column(sa.Column("page_number", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("bbox_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))
        batch.add_column(sa.Column("extraction_version", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("review_status", sa.String(length=24), nullable=False, server_default="unreviewed"))

    with op.batch_alter_table("model_registry") as batch:
        batch.add_column(sa.Column("training_snapshot", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))
        batch.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("status", sa.String(length=32), nullable=False, server_default="registered"))
        public_metadata_default = sa.text("'{}'::jsonb") if op.get_bind().dialect.name == "postgresql" else sa.text("'{}'")
        batch.add_column(sa.Column(
            "public_safe_metadata",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
            server_default=public_metadata_default,
        ))

    with op.batch_alter_table("reports") as batch:
        batch.add_column(sa.Column("conversation_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
        batch.create_foreign_key(
            "fk_reports_conversation_id_conversations",
            "conversations", ["conversation_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_reports_conversation_id", ["conversation_id"])

    with op.batch_alter_table("saved_properties") as batch:
        batch.add_column(sa.Column("watchlist_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
        batch.create_foreign_key(
            "fk_saved_properties_watchlist_id_watchlists",
            "watchlists", ["watchlist_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_saved_properties_watchlist_id", ["watchlist_id"])
    op.create_index(
        "uq_saved_properties_user_property_no_watchlist",
        "saved_properties",
        ["user_id", "property_id"],
        unique=True,
        postgresql_where=sa.text("watchlist_id IS NULL"),
        sqlite_where=sa.text("watchlist_id IS NULL"),
    )
    op.create_index(
        "uq_saved_properties_user_property_watchlist",
        "saved_properties",
        ["user_id", "property_id", "watchlist_id"],
        unique=True,
        postgresql_where=sa.text("watchlist_id IS NOT NULL"),
        sqlite_where=sa.text("watchlist_id IS NOT NULL"),
    )

    with op.batch_alter_table("valuations") as batch:
        batch.add_column(sa.Column("listing_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True))
        batch.add_column(sa.Column("model_version_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_valuations_listing_id_listings",
            "listings", ["listing_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_valuations_model_version_id_model_registry",
            "model_registry", ["model_version_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_valuations_listing_id", ["listing_id"])
        batch.create_index("ix_valuations_model_version_id", ["model_version_id"])


def _refuse_data_loss() -> None:
    bind = op.get_bind()
    new_tables = (
        "data_runs", "audit_logs", "conversations", "search_history", "user_preferences",
        "user_roles", "watchlists", "memory_entries", "messages", "agent_tasks",
        "chat_feedback", "investment_analyses", "report_versions", "agent_executions",
        "deletion_jobs", "doc_chunks", "document_access_logs", "property_price_history",
        "risk_findings", "deletion_job_artifacts", "document_field_corrections",
    )
    for table_name in new_tables:
        count = int(bind.execute(sa.text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one())
        if count:
            raise RuntimeError(
                f"Refusing downgrade: {table_name} contains {count} rows; "
                "archive the new data and write an approved data migration first."
            )

    introduced_values = (
        ("agent_runs", "conversation_id IS NOT NULL"),
        ("reports", "conversation_id IS NOT NULL"),
        ("saved_properties", "watchlist_id IS NOT NULL"),
        ("valuations", "listing_id IS NOT NULL OR model_version_id IS NOT NULL"),
        (
            "document_extractions",
            "page_number IS NOT NULL OR bbox_json IS NOT NULL OR extraction_version IS NOT NULL "
            "OR review_status <> 'unreviewed'",
        ),
    )
    for table_name, condition in introduced_values:
        count = int(bind.execute(sa.text(f"SELECT COUNT(*) FROM {table_name} WHERE {condition}")).scalar_one())
        if count:
            raise RuntimeError(
                f"Refusing downgrade: {table_name} has {count} rows using v2.4.3 fields."
            )

    metadata_condition = (
        "training_snapshot IS NOT NULL OR approved_at IS NOT NULL OR status <> 'registered' "
        "OR public_safe_metadata <> '{}'::jsonb"
        if bind.dialect.name == "postgresql"
        else "training_snapshot IS NOT NULL OR approved_at IS NOT NULL OR status <> 'registered' "
        "OR public_safe_metadata <> '{}'"
    )
    count = int(bind.execute(sa.text(
        f"SELECT COUNT(*) FROM model_registry WHERE {metadata_condition}"
    )).scalar_one())
    if count:
        raise RuntimeError(
            f"Refusing downgrade: model_registry has {count} rows using v2.4.3 fields."
        )


def downgrade() -> None:
    _refuse_data_loss()

    with op.batch_alter_table("valuations") as batch:
        batch.drop_index("ix_valuations_model_version_id")
        batch.drop_index("ix_valuations_listing_id")
        batch.drop_constraint("fk_valuations_model_version_id_model_registry", type_="foreignkey")
        batch.drop_constraint("fk_valuations_listing_id_listings", type_="foreignkey")
        batch.drop_column("model_version_id")
        batch.drop_column("listing_id")

    with op.batch_alter_table("saved_properties") as batch:
        batch.drop_index("uq_saved_properties_user_property_watchlist")
        batch.drop_index("uq_saved_properties_user_property_no_watchlist")
        batch.drop_index("ix_saved_properties_watchlist_id")
        batch.drop_constraint("fk_saved_properties_watchlist_id_watchlists", type_="foreignkey")
        batch.drop_column("watchlist_id")

    with op.batch_alter_table("reports") as batch:
        batch.drop_index("ix_reports_conversation_id")
        batch.drop_constraint("fk_reports_conversation_id_conversations", type_="foreignkey")
        batch.drop_column("conversation_id")

    with op.batch_alter_table("model_registry") as batch:
        batch.drop_column("public_safe_metadata")
        batch.drop_column("status")
        batch.drop_column("approved_at")
        batch.drop_column("training_snapshot")

    with op.batch_alter_table("document_extractions") as batch:
        batch.drop_column("review_status")
        batch.drop_column("extraction_version")
        batch.drop_column("bbox_json")
        batch.drop_column("page_number")

    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_index("ix_agent_runs_conversation_id")
        batch.drop_constraint("fk_agent_runs_conversation_id_conversations", type_="foreignkey")
        batch.drop_column("conversation_id")

    for table_name in (
        "document_field_corrections", "deletion_job_artifacts", "risk_findings",
        "property_price_history", "document_access_logs", "doc_chunks", "deletion_jobs",
        "agent_executions", "report_versions", "investment_analyses", "chat_feedback",
        "agent_tasks", "messages", "memory_entries", "watchlists", "user_roles",
        "user_preferences", "search_history", "conversations", "audit_logs", "data_runs",
    ):
        op.drop_table(table_name)
