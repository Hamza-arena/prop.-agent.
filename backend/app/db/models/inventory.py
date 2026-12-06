"""Inventory lifecycle models: listings, media, amenities, nearby places, and status history."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now

BigIdType = BigInteger().with_variant(Integer, "sqlite")


class Listing(Base, TimestampMixin):
    """Source-specific listing instance for one canonical property."""

    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_listing_id", name="uq_listing_source_external"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_listing_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    asking_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="PKR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Media(Base, TimestampMixin):
    """Deduplicated physical media object; attribution lives in property_media."""

    __tablename__ = "media"

    __table_args__ = (
        UniqueConstraint("storage_key", name="uq_media_storage_key"),
        UniqueConstraint("checksum", name="uq_media_checksum"),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PropertyMedia(Base, TimestampMixin):
    """Property/listing attribution for a deduplicated media object."""

    __tablename__ = "property_media"
    __table_args__ = (
        CheckConstraint(
            "role IN ('gallery', 'floor_plan', 'video', '360')",
            name="ck_property_media_role",
        ),
        Index(
            "uq_pm_property_media_source",
            "property_id",
            "media_id",
            "source_listing_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "uq_pm_one_primary_per_property",
            "property_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
            sqlite_where=text("is_primary = 1"),
        ),
        Index("idx_pm_property_sort", "property_id", "sort_order"),
        Index("idx_pm_media", "media_id"),
        Index(
            "idx_pm_source_listing",
            "source_listing_id",
            postgresql_where=text("source_listing_id IS NOT NULL"),
            sqlite_where=text("source_listing_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigIdType, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[int] = mapped_column(
        BigIdType, ForeignKey("media.id", ondelete="RESTRICT"), nullable=False
    )
    source_listing_id: Mapped[int | None] = mapped_column(
        BigIdType, ForeignKey("listings.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_primary: Mapped[bool] = mapped_column(default=False, nullable=False)


class PropertyTypeModel(Base, TimestampMixin):
    """Normalized property type taxonomy (house, plot, apartment, etc.)."""

    __tablename__ = "property_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="residential", nullable=False)


class PropertyImage(Base, TimestampMixin):
    """Uploaded or linked property image metadata (object-storage key)."""

    __tablename__ = "property_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Amenity(Base, TimestampMixin):
    """Property amenity catalog (e.g. Corner, Park Facing, Solar, Security)."""

    __tablename__ = "amenities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class PropertyAmenity(Base, TimestampMixin):
    """Many-to-many link between properties and amenities."""

    __tablename__ = "property_amenities"
    __table_args__ = (UniqueConstraint("property_id", "amenity_id", name="uq_prop_amenity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amenity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("amenities.id", ondelete="CASCADE"), nullable=False, index=True
    )


class NearbyPlace(Base, TimestampMixin):
    """Nearby school, hospital, park, or commercial hub."""

    __tablename__ = "nearby_places"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    place_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)


class PropertyStatusHistory(Base, TimestampMixin):
    """Append-only property status transition log."""

    __tablename__ = "property_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
