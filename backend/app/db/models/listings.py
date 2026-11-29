"""Data sources, ingestion jobs, raw listings, canonical properties, snapshots, features, embeddings."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, MarketProvenanceMixin, TimestampMixin, utc_now
from app.db.types import PortableJSON, PortableVector


class DataSource(Base, TimestampMixin):
    """Registered data source with license/terms note and reliability score."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # csv | json | manual | synthetic | licensed_feed
    license_terms_note: Mapped[str] = mapped_column(Text, nullable=False)
    terms_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_sync: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IngestionJob(Base, TimestampMixin):
    """Tracks each batch or manual ingestion run."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, ForeignKey("data_sources.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    flagged_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(PortableJSON, default=dict, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RawListing(Base, MarketProvenanceMixin):
    """Immutable original listing payload as received during ingestion."""

    __tablename__ = "raw_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ingestion_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ingestion_jobs.id"), nullable=True
    )
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)


class Property(Base, MarketProvenanceMixin):
    """Canonical normalized residential property record."""

    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    raw_listing_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("raw_listings.id"), nullable=True
    )
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id"), nullable=True, index=True
    )
    city_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cities.id"), nullable=True, index=True
    )
    area_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("areas.id"), nullable=True, index=True
    )
    sub_area_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sub_areas.id"), nullable=True, index=True
    )
    type_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("property_types.id"), nullable=True
    )
    listed_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    seller_customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), default="residential", nullable=False, index=True
    )
    property_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )  # house | plot | apartment
    purpose: Mapped[str] = mapped_column(String(16), default="sale", nullable=False)  # sale | rent

    # Currency stored as integer PKR rupees; always asking price
    price_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    original_area_value: Mapped[float] = mapped_column(Float, nullable=False)
    original_area_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    area_sqft: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    price_per_sqft: Mapped[float] = mapped_column(Float, nullable=False, index=True)

    bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    bathrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    raw_location_text: Mapped[str] = mapped_column(String(255), nullable=False)
    location_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geocode_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Data quality, deduplication, outliers, and freshness
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    missing_fields: Mapped[list[str]] = mapped_column(PortableJSON, default=list, nullable=False)
    duplicate_cluster_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_canonical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_outlier: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    outlier_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="available", nullable=False, index=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )


class ListingSnapshot(Base, MarketProvenanceMixin):
    """Historical price and status observations for a property."""

    __tablename__ = "listing_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    price_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class PropertyFeature(Base, TimestampMixin):
    """Materialized ML feature vector for a property."""

    __tablename__ = "property_features"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    feature_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    features_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)


class PropertyEmbedding(Base, TimestampMixin):
    """Multilingual vector embedding for hybrid search."""

    __tablename__ = "property_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(PortableVector(384), nullable=False)
