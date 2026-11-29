"""Property lifecycle state machine and inventory editing guards."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models.inventory import PropertyStatusHistory
from app.db.models.listings import Property
from app.permissions.policy import record_audit

VALID_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"available", "withdrawn"},
    "available": {"reserved", "withdrawn", "sold"},
    "reserved": {"available", "sold"},
    "withdrawn": {"available", "draft"},
    "sold": set(),  # Only reversible via explicit sale cancellation service
}


class InvalidStatusTransitionError(ValueError):
    """Raised when an illegal property status transition is attempted."""


class SoldPropertyLockedError(ValueError):
    """Raised when attempting to edit a sold/locked property."""


def transition_property_status(
    db: Session,
    *,
    prop: Property,
    to_status: str,
    actor_user_id: int | None,
    reason: str = "",
    allow_sale_cancellation_reopen: bool = False,
) -> Property:
    """Validate and apply a property lifecycle status transition with audit trail."""
    from_status = prop.status
    if from_status == "active":
        from_status = "available"

    if from_status == "sold" and to_status == "available" and allow_sale_cancellation_reopen:
        pass
    elif to_status not in VALID_TRANSITIONS.get(from_status, set()):
        raise InvalidStatusTransitionError(
            f"Invalid property status transition: {from_status} -> {to_status}"
        )

    prop.status = to_status
    if to_status == "sold":
        prop.locked_at = datetime.now(UTC)
    elif to_status == "available":
        prop.locked_at = None

    db.add(
        PropertyStatusHistory(
            property_id=prop.id,
            from_status=from_status,
            to_status=to_status,
            changed_by_user_id=actor_user_id,
            reason=reason,
        )
    )
    record_audit(
        db,
        actor_user_id=actor_user_id,
        action="property_status_change",
        resource_type="property",
        resource_id=str(prop.id),
        before_json={"status": from_status},
        after_json={"status": to_status, "reason": reason},
    )
    db.flush()
    return prop


def ensure_property_editable(prop: Property) -> None:
    """Raise SoldPropertyLockedError if property is sold or locked."""
    if prop.status == "sold" or prop.locked_at is not None:
        raise SoldPropertyLockedError("Sold properties are locked from normal edits.")
