"""Multi-city geography hierarchy: cities -> areas -> sub_areas, unit definitions, and aliases."""

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class City(Base, TimestampMixin):
    """Top-level city entity onboarded via Admin UI."""

    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    province: Mapped[str] = mapped_column(String(64), default="Punjab", nullable=False)
    country: Mapped[str] = mapped_column(String(64), default="Pakistan", nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), default="active", nullable=False, index=True
    )  # draft | active | inactive


class Area(Base, TimestampMixin):
    """Society or major area within a city."""

    __tablename__ = "areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    city_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    phase: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SubArea(Base, TimestampMixin):
    """Block, sector, or street within an area."""

    __tablename__ = "sub_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    area_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(32), default="block", nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)


class AreaUnitDefinition(Base, TimestampMixin):
    """Per-area Marla/Kanal conversion rules."""

    __tablename__ = "area_unit_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    area_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("areas.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    marla_sqft: Mapped[float] = mapped_column(Float, default=272.25, nullable=False)
    kanal_marlas: Mapped[int] = mapped_column(Integer, default=20, nullable=False)


class CitySetting(Base, TimestampMixin):
    """Per-city valuation gating, commission defaults, and cost profile link."""

    __tablename__ = "city_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    city_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cities.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    default_commission_pct: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    min_comps_for_valuation: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    cost_profile_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cost_profiles.id"), nullable=True
    )


class Location(Base, TimestampMixin):
    """Legacy locations table kept during expand->migrate transition."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canonical_code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    society: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    phase: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    block: Mapped[str | None] = mapped_column(String(64), nullable=True)
    street: Mapped[str | None] = mapped_column(String(64), nullable=True)
    level: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("locations.id"), nullable=True)

    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    marla_sqft: Mapped[float] = mapped_column(Float, default=272.25, nullable=False)
    kanal_marlas: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LocationAlias(Base, TimestampMixin):
    """Alias strings resolving to a canonical Area/Location."""

    __tablename__ = "location_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    city_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cities.id", ondelete="CASCADE"), nullable=True, index=True
    )
    area_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=True, index=True
    )
    alias_text: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_alias: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
