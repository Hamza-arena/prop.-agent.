"""Saved items, alerts, feedback, human review queue, model registry, and eval runs."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.models.inventory import BigIdType
from app.db.types import PortableJSON


class SavedProperty(Base, TimestampMixin):
    __tablename__ = "saved_properties"
    __table_args__ = (
        Index(
            "uq_saved_properties_user_property_no_watchlist",
            "user_id",
            "property_id",
            unique=True,
            sqlite_where=text("watchlist_id IS NULL"),
            postgresql_where=text("watchlist_id IS NULL"),
        ),
        Index(
            "uq_saved_properties_user_property_watchlist",
            "user_id",
            "property_id",
            "watchlist_id",
            unique=True,
            sqlite_where=text("watchlist_id IS NOT NULL"),
            postgresql_where=text("watchlist_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False
    )
    watchlist_id: Mapped[int | None] = mapped_column(
        BigIdType, ForeignKey("watchlists.id", ondelete="SET NULL"), nullable=True, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class SavedSearch(Base, TimestampMixin):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    filters_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Alert(Base, TimestampMixin):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    saved_search_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("saved_searches.id"), nullable=True
    )
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=True
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Feedback(Base, TimestampMixin):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    session_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("research_sessions.id"), nullable=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 (up) | -1 (down)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReviewQueue(Base, TimestampMixin):
    """Human-in-the-loop review queue for low-confidence locations, duplicates, risk, OCR."""

    __tablename__ = "review_queue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # location_match | duplicate_cluster | price_outlier | risk_flag | ocr_low_confidence
    reference_id: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending | approved | rejected
    reviewed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelRegistry(Base, TimestampMixin):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    data_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    params_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    is_promoted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    training_snapshot: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="registered", server_default="registered", nullable=False
    )
    public_safe_metadata: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, default=dict, server_default=text("'{}'"), nullable=False
    )


class EvalRun(Base, TimestampMixin):
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    suite_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    report_path: Mapped[str] = mapped_column(String(512), nullable=False)
