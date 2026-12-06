"""Canonical v2.4.3 persistence entities not represented by legacy ORM tables."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now
from app.db.models.inventory import BigIdType
from app.db.types import PortableJSON, PortableVector


class UserPreference(Base, TimestampMixin):
    """Per-user localization and research defaults."""

    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_preferences_user"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preferred_city_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cities.id", ondelete="SET NULL"), nullable=True
    )
    currency: Mapped[str] = mapped_column(String(3), default="PKR", nullable=False)
    area_unit: Mapped[str] = mapped_column(String(24), default="marla", nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    persona_preferences: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, default=dict, nullable=False
    )
    memory_global_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Conversation(Base, TimestampMixin):
    """User-owned AI conversation metadata."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    context_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    memory_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(Base, TimestampMixin):
    """One message in a conversation; payload may contain validated structured data."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        BigIdType, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_payload: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON, nullable=True)


class AgentTask(Base, TimestampMixin):
    """Task-level child record for an agent run."""

    __tablename__ = "agent_tasks"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    agent_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    input_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    output_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PropertyPriceHistory(Base):
    """Append-only observed asking-price changes for a source listing."""

    __tablename__ = "property_price_history"
    __table_args__ = (
        Index("ix_property_price_history_listing_observed", "listing_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigIdType, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    observed_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="PKR", nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class InvestmentAnalysis(Base, TimestampMixin):
    """Saved input assumptions and computed investment output."""

    __tablename__ = "investment_analyses"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_name: Mapped[str] = mapped_column(String(128), nullable=False)
    input_assumptions: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    output_metrics: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)


class RiskFinding(Base, TimestampMixin):
    """Potential property, listing, or document issue queued for human review."""

    __tablename__ = "risk_findings"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 1", name="ck_risk_findings_score_range"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="SET NULL"), nullable=True, index=True
    )
    listing_id: Mapped[int | None] = mapped_column(
        BigIdType, ForeignKey("listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    finding_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    score: Mapped[float] = mapped_column(nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="needs_review", nullable=False)


class Watchlist(Base, TimestampMixin):
    """Named, user-owned property collection."""

    __tablename__ = "watchlists"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_watchlists_user_name"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)


class CanonicalAuditLog(Base):
    """Append-only audit event stream required by the canonical API contract."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)


class DataRun(Base, TimestampMixin):
    """One administrative ingestion/data-quality pipeline run."""

    __tablename__ = "data_runs"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    source_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    run_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SearchHistory(Base, TimestampMixin):
    """User-visible record of a search and its normalized, typed filters."""

    __tablename__ = "search_history"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    query_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    filters_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
    result_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AgentExecution(Base, TimestampMixin):
    """Per-agent execution detail separate from the top-level agent run."""

    __tablename__ = "agent_executions"
    __table_args__ = (Index("ix_agent_executions_run_created", "agent_run_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    agent_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    agent_task_id: Mapped[int | None] = mapped_column(
        BigIdType, ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    input_json: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON, nullable=True)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class DocChunk(Base, TimestampMixin):
    """Redacted document chunk and vector representation for retrieval."""

    __tablename__ = "doc_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_doc_chunks_document_index"),
        Index(
            "ix_doc_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(1024), nullable=True)


class UserRole(Base, TimestampMixin):
    """Explicit user-to-role membership, independent of legacy users.role_id."""

    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )


class DocumentAccessLog(Base):
    """Append-only access record for private documents and limited review views."""

    __tablename__ = "document_access_logs"
    __table_args__ = (Index("ix_document_access_logs_document_time", "document_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    access_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    case_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class DocumentFieldCorrection(Base):
    """Append-only user correction record with encrypted before/after field values."""

    __tablename__ = "document_field_corrections"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    extraction_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document_extractions.id", ondelete="SET NULL"), nullable=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    previous_value_ciphertext: Mapped[bytes | None] = mapped_column(nullable=True)
    corrected_value_ciphertext: Mapped[bytes] = mapped_column(nullable=False)
    correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MemoryEntry(Base, TimestampMixin):
    """User-controlled encrypted memory item with optional conversation scope."""

    __tablename__ = "memory_entries"

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[int | None] = mapped_column(
        BigIdType, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    encrypted_content: Mapped[bytes] = mapped_column(nullable=False)
    memory_type: Mapped[str] = mapped_column(String(48), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChatFeedback(Base, TimestampMixin):
    """Feedback tied to a specific assistant message and trace."""

    __tablename__ = "chat_feedback"
    __table_args__ = (
        CheckConstraint("rating IN (-1, 0, 1)", name="ck_chat_feedback_rating"),
        UniqueConstraint("user_id", "message_id", name="uq_chat_feedback_user_message"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[int] = mapped_column(
        BigIdType, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReportVersion(Base):
    """Immutable snapshot for a user-facing report revision."""

    __tablename__ = "report_versions"
    __table_args__ = (UniqueConstraint("report_id", "version", name="uq_report_versions_report_version"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class DeletionJob(Base, TimestampMixin):
    """Two-phase user-data deletion request, separate from backup purge state."""

    __tablename__ = "deletion_jobs"
    __table_args__ = (Index("ix_deletion_jobs_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retention_policy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    estimated_purge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    backup_purge_status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)


class DeletionJobArtifact(Base):
    """State and evidence for one artifact in a deletion job."""

    __tablename__ = "deletion_job_artifacts"
    __table_args__ = (
        UniqueConstraint("deletion_job_id", "artifact_type", name="uq_deletion_job_artifact_type"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    deletion_job_id: Mapped[int] = mapped_column(
        BigIdType, ForeignKey("deletion_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    manifest_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    worker_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
