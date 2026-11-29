"""CRM models: lead sources, customers, contacts, encrypted identity, preferences, notes, activity, inquiries, viewings."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class LeadSource(Base, TimestampMixin):
    __tablename__ = "lead_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class Customer(Base, TimestampMixin):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    customer_type: Mapped[str] = mapped_column(
        String(32), default="buyer", nullable=False
    )  # buyer | seller | investor
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    assigned_agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    lead_source_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("lead_sources.id"), nullable=True
    )
    tags: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    kyc_complete: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_followup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CustomerContact(Base, TimestampMixin):
    __tablename__ = "customer_contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_type: Mapped[str] = mapped_column(String(32), nullable=False)  # phone | email | whatsapp
    contact_value: Mapped[str] = mapped_column(String(128), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class CustomerIdentity(Base, TimestampMixin):
    """Field-level AES-256-GCM encrypted sensitive customer identity."""

    __tablename__ = "customer_identity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    cnic_masked: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    cnic_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    cnic_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    dob_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)


class CustomerPreference(Base, TimestampMixin):
    __tablename__ = "customer_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preferred_city: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preferred_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    max_budget_pkr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class CustomerNote(Base, TimestampMixin):
    __tablename__ = "customer_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    note_text: Mapped[str] = mapped_column(Text, nullable=False)


class CustomerActivity(Base, TimestampMixin):
    """Append-only customer timeline & data access log."""

    __tablename__ = "customer_activity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    activity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class Inquiry(Base, TimestampMixin):
    __tablename__ = "inquiries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Viewing(Base, TimestampMixin):
    __tablename__ = "viewings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="scheduled", nullable=False)
    feedback: Mapped[str] = mapped_column(Text, default="", nullable=False)
