"""Saved properties, saved searches, and in-app alerts endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.errors import AppError
from app.db.models.auth import User
from app.db.models.engagement import Alert, SavedProperty, SavedSearch
from app.db.session import get_db

router = APIRouter()


class SavePropertyRequest(BaseModel):
    property_id: int
    notes: str | None = None


class SaveSearchRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    filters: dict[str, Any]


@router.post("/saved-properties")
def save_property(
    payload: SavePropertyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = SavedProperty(user_id=user.id, property_id=payload.property_id, notes=payload.notes)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "property_id": item.property_id}


@router.get("/saved-properties")
def list_saved_properties(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(SavedProperty)
        .where(SavedProperty.user_id == user.id)
        .order_by(SavedProperty.id.desc())
    ).all()
    return [{"id": r.id, "property_id": r.property_id, "notes": r.notes} for r in rows]


@router.post("/saved-searches")
def create_saved_search(
    payload: SaveSearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ss = SavedSearch(user_id=user.id, name=payload.name, filters_json=payload.filters, is_active=True)
    db.add(ss)
    db.commit()
    db.refresh(ss)
    return {"id": ss.id, "name": ss.name, "filters": ss.filters_json}


@router.get("/saved-searches")
def list_saved_searches(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(SavedSearch)
        .where(SavedSearch.user_id == user.id)
        .order_by(SavedSearch.id.desc())
    ).all()
    return [
        {"id": r.id, "name": r.name, "filters": r.filters_json, "is_active": r.is_active}
        for r in rows
    ]


@router.get("/alerts")
def list_alerts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Alert).where(Alert.user_id == user.id).order_by(Alert.id.desc())
    ).all()
    return [
        {
            "id": a.id,
            "saved_search_id": a.saved_search_id,
            "property_id": a.property_id,
            "message": a.message,
            "is_read": a.is_read,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/alerts/{alert_id}/read")
def mark_alert_read(
    alert_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    alert = db.get(Alert, alert_id)
    if alert is None or alert.user_id != user.id:
        raise AppError(code="not_found", message="Alert not found", status_code=404)
    alert.is_read = True
    db.commit()
    return {"id": alert.id, "is_read": True}
