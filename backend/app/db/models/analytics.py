"""Comparables, valuations, rent estimates, cost profiles, investment scenarios, and risk flags."""

from typing import Any

from sqlalchemy import BigInteger, Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, MarketProvenanceMixin, TimestampMixin
from app.db.types import PortableJSON


class Comparable(Base, MarketProvenanceMixin):
    """Comparable property link used in valuation evidence."""

    __tablename__ = "comparables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    comparable_property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)


class Valuation(Base, MarketProvenanceMixin):
    """Model-based valuation estimate with interval and evidence."""

    __tablename__ = "valuations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    model_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), nullable=True, index=True
    )
    estimate_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    low_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    high_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    confidence_label: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    comparable_ids: Mapped[list[int]] = mapped_column(PortableJSON, default=list, nullable=False)
    feature_contributions: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, default=dict, nullable=False
    )


class RentEstimate(Base, MarketProvenanceMixin):
    """Estimated monthly rent for a property or area/type."""

    __tablename__ = "rent_estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=True, index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id"), nullable=True, index=True
    )
    monthly_rent_pkr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    confidence_label: Mapped[str] = mapped_column(String(16), nullable=False)
    method: Mapped[str] = mapped_column(String(64), nullable=False)


class CostProfile(Base, TimestampMixin):
    """Editable transaction cost and tax assumptions (seeded with placeholders)."""

    __tablename__ = "cost_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    province: Mapped[str] = mapped_column(String(64), default="Punjab", nullable=False)
    stamp_duty_pct: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    cvt_pct: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    withholding_tax_pct: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    registration_fee_pct: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    agent_commission_pct: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    disclaimer_note: Mapped[str] = mapped_column(
        Text,
        default="Rates change by year and province; verify current rates before deciding.",
        nullable=False,
    )


class InvestmentScenario(Base, TimestampMixin):
    """Saved deterministic investment simulation."""

    __tablename__ = "investment_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    assumptions_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    results_json: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)


class RiskFlag(Base, MarketProvenanceMixin):
    """Potential risk/anomaly signals requiring human review."""

    __tablename__ = "risk_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flag_type: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(PortableJSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="needs_review", nullable=False
    )  # needs_review | confirmed | dismissed
