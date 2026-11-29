"""User feedback endpoint (thumbs up/down + reason)."""

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models.engagement import Feedback
from app.db.session import get_db

router = APIRouter()


class FeedbackRequest(BaseModel):
    """Thumbs up (1) or down (-1) feedback on research results."""

    session_id: int | None = None
    rating: Literal[1, -1]
    reason: str | None = None


@router.post("/feedback")
def submit_feedback(payload: FeedbackRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Store user feedback for evaluation and relevance tuning."""
    fb = Feedback(
        session_id=payload.session_id,
        rating=payload.rating,
        reason=payload.reason,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "rating": fb.rating, "status": "recorded"}
