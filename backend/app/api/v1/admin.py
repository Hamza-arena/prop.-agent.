"""Admin endpoints for data sources, ingestion, and human-in-the-loop review queue."""

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.data_pipeline.pipeline import (
    ingest_listings,
    parse_csv_listings,
    parse_json_listings,
)
from app.db.models.engagement import EvalRun, ModelRegistry, ReviewQueue
from app.db.models.listings import DataSource
from app.db.session import get_db

router = APIRouter(prefix="/admin")


class ManualListingInput(BaseModel):
    """Manual property entry payload."""

    title: str = Field(min_length=3, max_length=300)
    description: str = ""
    property_type: str
    purpose: Literal["sale", "rent"] = "sale"
    price: str | int
    area_value: float | str
    area_unit: str
    location: str
    bedrooms: int | None = None
    bathrooms: int | None = None
    latitude: float | None = None
    longitude: float | None = None


class ReviewResolutionRequest(BaseModel):
    """Approve or reject a review queue item."""

    decision: Literal["approved", "rejected"]


def _get_or_create_source(db: Session, name: str, source_type: str) -> DataSource:
    source = db.scalar(select(DataSource).where(DataSource.name == name))
    if source is None:
        source = DataSource(
            name=name,
            source_type=source_type,
            license_terms_note=f"Admin-managed {source_type} source.",
            terms_acknowledged=True,
            reliability_score=0.80,
            is_enabled=True,
        )
        db.add(source)
        db.flush()
    return source


@router.get("/sources")
def list_sources(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """List registered data sources and reliability scores."""
    sources = db.scalars(select(DataSource).order_by(DataSource.id)).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "source_type": s.source_type,
            "license_terms_note": s.license_terms_note,
            "terms_acknowledged": s.terms_acknowledged,
            "reliability_score": s.reliability_score,
            "is_enabled": s.is_enabled,
            "last_sync": s.last_sync.isoformat() if s.last_sync else None,
        }
        for s in sources
    ]


@router.post("/ingestion/upload")
async def upload_listings(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ingest a CSV or JSON file of property listings."""
    filename = (file.filename or "").lower()
    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise AppError(code="file_too_large", message="Upload exceeds 10 MB limit", status_code=413)

    text = raw_bytes.decode("utf-8-sig")
    if filename.endswith(".csv"):
        records = parse_csv_listings(text)
        source = _get_or_create_source(db, "CSV Admin Upload", "csv")
    elif filename.endswith(".json"):
        records = parse_json_listings(text)
        source = _get_or_create_source(db, "JSON Admin Upload", "json")
    else:
        raise AppError(
            code="unsupported_format",
            message="Only .csv and .json files are supported",
            status_code=400,
        )

    job = ingest_listings(db, records, source=source, is_synthetic=False)
    db.commit()
    return {
        "job_id": job.id,
        "status": job.status,
        "total_records": job.total_records,
        "accepted_records": job.accepted_records,
        "flagged_records": job.flagged_records,
        "rejected_records": job.rejected_records,
    }


@router.post("/ingestion/manual")
def create_manual_listing(
    payload: ManualListingInput,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ingest a single manual property entry through the full normalization pipeline."""
    source = _get_or_create_source(db, "Manual Admin Entry", "manual")
    job = ingest_listings(db, [payload.model_dump()], source=source, is_synthetic=False)
    db.commit()
    return {
        "job_id": job.id,
        "status": job.status,
        "accepted_records": job.accepted_records,
        "flagged_records": job.flagged_records,
        "rejected_records": job.rejected_records,
    }


@router.get("/review-queue")
def list_review_queue(
    status: str = "pending",
    limit: int = 50,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List items awaiting human review."""
    items = db.scalars(
        select(ReviewQueue)
        .where(ReviewQueue.status == status)
        .order_by(ReviewQueue.id.desc())
        .limit(min(limit, 200))
    ).all()
    return [
        {
            "id": item.id,
            "item_type": item.item_type,
            "reference_id": item.reference_id,
            "confidence": item.confidence,
            "reason": item.reason,
            "payload": item.payload_json,
            "status": item.status,
            "created_at": item.created_at.isoformat(),
        }
        for item in items
    ]


@router.post("/review-queue/{item_id}/resolve")
def resolve_review_item(
    item_id: int,
    body: ReviewResolutionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Approve or reject a queued item."""
    item = db.get(ReviewQueue, item_id)
    if item is None:
        raise AppError(code="not_found", message="Review queue item not found", status_code=404)
    item.status = body.decision
    item.reviewed_at = datetime.now(UTC)
    db.commit()
    return {"id": item.id, "status": item.status}


@router.get("/models")
def list_models(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """List registered ML models and promotion status."""
    rows = db.scalars(select(ModelRegistry).order_by(ModelRegistry.id.desc())).all()
    return [
        {
            "id": m.id,
            "model_name": m.model_name,
            "version": m.version,
            "is_promoted": m.is_promoted,
            "metrics": m.metrics_json,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.get("/eval")
def list_eval_runs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """List recorded evaluation runs."""
    rows = db.scalars(select(EvalRun).order_by(EvalRun.id.desc())).all()
    return [
        {
            "id": e.id,
            "suite_name": e.suite_name,
            "metrics": e.metrics_json,
            "report_path": e.report_path,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]
