"""PropertyMedia primary-selection and backfill invariants (v2.4.3)."""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models.inventory import PropertyMedia


def set_primary_media(db: Session, *, property_media_id: int) -> PropertyMedia:
    """Atomically promote one PropertyMedia row to primary for its property across all sources."""
    target = db.get(PropertyMedia, property_media_id)
    if target is None:
        raise ValueError(f"PropertyMedia {property_media_id} not found.")

    db.execute(
        update(PropertyMedia)
        .where(
            PropertyMedia.property_id == target.property_id,
            PropertyMedia.is_primary.is_(True),
            PropertyMedia.id != target.id,
        )
        .values(is_primary=False)
    )
    db.flush()
    target.is_primary = True
    db.flush()
    return target


def backfill_missing_primary_media(db: Session) -> int:
    """Ensure every property with at least one PropertyMedia row has exactly one primary row."""
    props_with_media = set(
        db.scalars(select(PropertyMedia.property_id).distinct()).all()
    )
    props_with_primary = set(
        db.scalars(
            select(PropertyMedia.property_id)
            .where(PropertyMedia.is_primary.is_(True))
            .distinct()
        ).all()
    )
    missing = sorted(props_with_media - props_with_primary)
    updated = 0
    for pid in missing:
        first_pm = db.scalar(
            select(PropertyMedia)
            .where(PropertyMedia.property_id == pid)
            .order_by(PropertyMedia.sort_order.asc(), PropertyMedia.id.asc())
        )
        if first_pm is not None:
            first_pm.is_primary = True
            updated += 1
    if updated:
        db.flush()
    return updated


def count_properties_with_zero_primary_media(db: Session) -> int:
    """Return count of properties that have media rows but zero primary rows."""
    props_with_media = set(db.scalars(select(PropertyMedia.property_id).distinct()).all())
    if not props_with_media:
        return 0
    props_with_primary = set(
        db.scalars(
            select(PropertyMedia.property_id)
            .where(PropertyMedia.is_primary.is_(True))
            .distinct()
        ).all()
    )
    return len(props_with_media - props_with_primary)


def count_primary_rows_for_property(db: Session, *, property_id: int) -> int:
    """Return number of primary PropertyMedia rows for one property."""
    return int(
        db.scalar(
            select(func.count(PropertyMedia.id)).where(
                PropertyMedia.property_id == property_id,
                PropertyMedia.is_primary.is_(True),
            )
        )
        or 0
    )
