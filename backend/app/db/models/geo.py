"""Canonical location hierarchy and alias dictionary models."""

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Location(Base, TimestampMixin):
    """Canonical location hierarchy: City -> Society -> Phase -> Block -> Street."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canonical_code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    society: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    phase: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    block: Mapped[str | None] = mapped_column(String(64), nullable=True)
    street: Mapped[str | None] = mapped_column(String(64), nullable=True)
    level: Mapped[str] = mapped_column(String(32), nullable=False)  # city|society|phase|block|street
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("locations.id"), nullable=True)

    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Society-configurable unit definition (default 272.25 sq ft per Marla)
    marla_sqft: Mapped[float] = mapped_column(Float, default=272.25, nullable=False)
    kanal_marlas: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LocationAlias(Base, TimestampMixin):
    """Alias strings resolving to a canonical Location."""

    __tablename__ = "location_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias_text: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_alias: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
