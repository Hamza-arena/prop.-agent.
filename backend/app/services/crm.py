"""CRM service: agent-scoped customers, AES-GCM encrypted identity, reveal-with-audit, merge, export."""

import csv
import hashlib
import io
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_text, encrypt_text, mask_cnic, redact_pii
from app.db.models.auth import User
from app.db.models.crm import (
    Customer,
    CustomerActivity,
    CustomerContact,
    CustomerIdentity,
    CustomerNote,
    Inquiry,
    Viewing,
)
from app.permissions.policy import has_permission, record_audit


def can_access_customer(db: Session, user: User, customer: Customer) -> bool:
    """Return True if user holds customers.view_all or is the assigned agent."""
    if has_permission(db, user, "customers.view_all"):
        return True
    return has_permission(db, user, "customers.view_own") and customer.assigned_agent_id == user.id


def list_accessible_customers(db: Session, user: User, *, query: str = "") -> list[Customer]:
    """List customers scoped by user permissions."""
    stmt = select(Customer).order_by(Customer.id.desc())
    if not has_permission(db, user, "customers.view_all"):
        if not has_permission(db, user, "customers.view_own"):
            return []
        stmt = stmt.where(Customer.assigned_agent_id == user.id)
    rows = list(db.scalars(stmt).all())
    if query:
        q = query.lower()
        rows = [c for c in rows if q in c.full_name.lower() or q in c.tags.lower()]
    return rows


def set_customer_identity(
    db: Session,
    *,
    customer_id: int,
    field_key: str,
    cnic: str | None = None,
    address: str | None = None,
    dob: str | None = None,
) -> CustomerIdentity:
    """Encrypt and store sensitive customer identity fields with masked CNIC."""
    ident = db.scalar(
        select(CustomerIdentity).where(CustomerIdentity.customer_id == customer_id)
    )
    if ident is None:
        ident = CustomerIdentity(customer_id=customer_id)
        db.add(ident)

    if cnic:
        clean_cnic = cnic.strip()
        ident.cnic_masked = mask_cnic(clean_cnic)
        ident.cnic_hash = hashlib.sha256(clean_cnic.encode("utf-8")).hexdigest()
        ident.cnic_encrypted = encrypt_text(clean_cnic, field_key, purpose="field")
    if address:
        ident.address_encrypted = encrypt_text(address.strip(), field_key, purpose="field")
    if dob:
        ident.dob_encrypted = encrypt_text(dob.strip(), field_key, purpose="field")
    db.flush()
    return ident


def reveal_customer_identity(
    db: Session,
    *,
    actor: User,
    customer: Customer,
    field_key: str,
    reason: str,
    ip_address: str | None = None,
) -> dict[str, str]:
    """Decrypt sensitive customer fields after permission check, requiring a reason & logging audit."""
    if not has_permission(db, actor, "customers.reveal_identity"):
        raise PermissionError("Missing customers.reveal_identity permission")
    if not reason.strip():
        raise ValueError("A typed reason is required to reveal customer identity")

    ident = db.scalar(
        select(CustomerIdentity).where(CustomerIdentity.customer_id == customer.id)
    )
    revealed: dict[str, str] = {}
    if ident:
        if ident.cnic_encrypted:
            revealed["cnic"] = decrypt_text(ident.cnic_encrypted, field_key, purpose="field")
        if ident.address_encrypted:
            revealed["address"] = decrypt_text(ident.address_encrypted, field_key, purpose="field")
        if ident.dob_encrypted:
            revealed["dob"] = decrypt_text(ident.dob_encrypted, field_key, purpose="field")

    db.add(
        CustomerActivity(
            customer_id=customer.id,
            actor_user_id=actor.id,
            activity_type="identity_revealed",
            summary=redact_pii(f"Identity revealed by user #{actor.id}. Reason: {reason.strip()}"),
        )
    )
    record_audit(
        db,
        actor_user_id=actor.id,
        action="customer_identity_reveal",
        resource_type="customer_identity",
        resource_id=str(customer.id),
        after_json={"reason": redact_pii(reason.strip())},
        ip_address=ip_address,
    )
    db.flush()
    return revealed


def export_customers_csv(db: Session, *, actor: User, customers: list[Customer]) -> str:
    """Export permitted customer list (masked identity only) and audit the export."""
    if not has_permission(db, actor, "customers.export"):
        raise PermissionError("Missing customers.export permission")

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "full_name", "customer_type", "status", "assigned_agent_id", "kyc_complete"])
    for c in customers:
        writer.writerow([c.id, c.full_name, c.customer_type, c.status, c.assigned_agent_id, c.kyc_complete])

    record_audit(
        db,
        actor_user_id=actor.id,
        action="customers_csv_export",
        resource_type="customer",
        resource_id=f"count:{len(customers)}",
    )
    db.flush()
    return buf.getvalue()


def merge_customers(
    db: Session,
    *,
    actor: User,
    primary: Customer,
    duplicate: Customer,
) -> Customer:
    """Merge duplicate customer's contacts, notes, inquiries, and viewings into primary."""
    if not has_permission(db, actor, "customers.merge"):
        raise PermissionError("Missing customers.merge permission")
    if primary.id == duplicate.id:
        return primary

    child_models: tuple[Any, ...] = (CustomerContact, CustomerNote, CustomerActivity, Inquiry, Viewing)
    for model in child_models:
        rows: list[Any] = list(db.scalars(select(model).where(model.customer_id == duplicate.id)).all())
        for row in rows:
            row.customer_id = primary.id

    duplicate.status = "merged"
    db.add(
        CustomerActivity(
            customer_id=primary.id,
            actor_user_id=actor.id,
            activity_type="customer_merged",
            summary=f"Merged duplicate customer #{duplicate.id} into #{primary.id}.",
        )
    )
    record_audit(
        db,
        actor_user_id=actor.id,
        action="customer_merge",
        resource_type="customer",
        resource_id=str(primary.id),
        after_json={"merged_from": duplicate.id, "merged_into": primary.id},
    )
    db.flush()
    return primary


def log_customer_interaction(
    db: Session,
    *,
    customer: Customer,
    actor_user_id: int | None,
    activity_type: str,
    summary: str,
) -> None:
    """Append PII-redacted activity entry and update last_contact_at."""
    customer.last_contact_at = datetime.now(UTC)
    db.add(
        CustomerActivity(
            customer_id=customer.id,
            actor_user_id=actor_user_id,
            activity_type=activity_type,
            summary=redact_pii(summary),
        )
    )
    db.flush()
