"""Market coverage indicator endpoint."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.data_pipeline.coverage import compute_coverage_report
from app.db.session import get_db

router = APIRouter()


@router.get("/coverage")
def get_market_coverage(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return market coverage report by area, property type, price band, and staleness."""
    settings = get_settings()
    return compute_coverage_report(db, stale_days=settings.stale_listing_days)
