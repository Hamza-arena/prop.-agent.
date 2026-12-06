"""FastAPI v2.4.3 Admin Data Sources & Ingestion Jobs router."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import (
    DataSourceCreateRequest,
    DataSourcePatchRequest,
    IngestionTriggerRequest,
)
from app.contracts.responses import (
    DataSourceListResponse,
    DataSourceResponse,
    IngestionJobListResponse,
    IngestionJobResponse,
)
from app.data_pipeline.reliability import compute_source_reliability
from app.db.models.listings import DataSource, IngestionJob, Property
from app.permissions.policy import record_audit

router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])

_READ_ROLES: tuple[str, ...] = ("data_curator", "model_operator", "admin")
_INGEST_WRITE_ROLES: tuple[str, ...] = ("model_operator", "admin")
_SOURCE_WRITE_ROLES: tuple[str, ...] = ("admin",)


def _source_uuid(source_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:source:{source_id}")


def _job_uuid(job_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:job:{job_id}")


def _parse_license_meta(raw_note: str) -> dict[str, str]:
    try:
        parsed = json.loads(raw_note)
        if isinstance(parsed, dict):
            return {
                "license_reference": str(parsed.get("license_reference", "unspecified")),
                "permitted_use": str(parsed.get("permitted_use", raw_note)),
                "refresh_policy": str(parsed.get("refresh_policy", "manual")),
            }
    except Exception:
        pass
    return {
        "license_reference": raw_note[:120] or "unspecified",
        "permitted_use": raw_note or "internal research",
        "refresh_policy": "manual",
    }


def _to_source_response(db: Session, src: DataSource) -> DataSourceResponse:
    meta = _parse_license_meta(src.license_terms_note)
    sample_size = int(
        db.scalar(select(func.count(Property.id)).where(Property.source_id == src.id)) or 0
    )
    rel_status = compute_source_reliability(
        sample_size=sample_size,
        reliability_score=src.reliability_score,
        last_sync=src.last_sync,
    )
    return DataSourceResponse(
        id=_source_uuid(src.id),
        name=src.name,
        source_type=src.source_type,
        license_reference=meta["license_reference"],
        permitted_use=meta["permitted_use"],
        refresh_policy=meta["refresh_policy"],
        active=src.is_enabled,
        reliability_status=rel_status,
        last_successful_ingest_at=src.last_sync,
    )


def _to_job_response(job: IngestionJob) -> IngestionJobResponse:
    return IngestionJobResponse(
        id=_job_uuid(job.id),
        source_id=_source_uuid(job.source_id),
        status=job.status,
        total_records=job.total_records,
        accepted_records=job.accepted_records,
        flagged_records=job.flagged_records,
        rejected_records=job.rejected_records,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


def _resolve_source_by_uuid(db: Session, source_uuid: uuid.UUID) -> DataSource | None:
    for src in db.scalars(select(DataSource)).all():
        if _source_uuid(src.id) == source_uuid:
            return src
    return None


@router.get("/data-sources", response_model=DataSourceListResponse)
def list_data_sources(
    principal: SessionPrincipal = Depends(require_v2_permission("data_source:read", _READ_ROLES)),
    db: Session = Depends(get_db),
) -> DataSourceListResponse:
    """List registered data sources with license metadata and live reliability status."""
    _ = principal
    sources = list(db.scalars(select(DataSource).order_by(DataSource.id.asc())).all())
    items = [_to_source_response(db, s) for s in sources]
    return DataSourceListResponse(items=items, total=len(items))


@router.post("/data-sources", response_model=DataSourceResponse, status_code=status.HTTP_201_CREATED)
def create_data_source(
    payload: DataSourceCreateRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("data_source:write", _SOURCE_WRITE_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    """Register an authorized data source with explicit license, permitted use, and refresh policy."""
    if db.scalar(select(DataSource).where(DataSource.name == payload.name)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A data source with this name already exists.",
        )

    note_json = json.dumps(
        {
            "license_reference": payload.license_reference,
            "permitted_use": payload.permitted_use,
            "refresh_policy": payload.refresh_policy,
        }
    )
    src = DataSource(
        name=payload.name,
        source_type=payload.source_type,
        license_terms_note=note_json,
        terms_acknowledged=True,
        reliability_score=0.75,
        is_enabled=True,
    )
    db.add(src)
    db.flush()
    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_data_source_created",
        resource_type="data_source",
        resource_id=str(src.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return _to_source_response(db, src)


@router.get("/data-sources/{source_id}", response_model=DataSourceResponse)
def get_data_source(
    source_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("data_source:read", _READ_ROLES)),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    """Retrieve one data source by its public UUID."""
    _ = principal
    src = _resolve_source_by_uuid(db, source_id)
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found.")
    return _to_source_response(db, src)


@router.patch("/data-sources/{source_id}", response_model=DataSourceResponse)
def patch_data_source(
    source_id: uuid.UUID,
    payload: DataSourcePatchRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("data_source:write", _SOURCE_WRITE_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DataSourceResponse:
    """Update data source license metadata or active status."""
    src = _resolve_source_by_uuid(db, source_id)
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found.")

    meta: dict[str, Any] = _parse_license_meta(src.license_terms_note)
    if payload.name is not None:
        src.name = payload.name
    if payload.license_reference is not None:
        meta["license_reference"] = payload.license_reference
    if payload.permitted_use is not None:
        meta["permitted_use"] = payload.permitted_use
    if payload.refresh_policy is not None:
        meta["refresh_policy"] = payload.refresh_policy
    if payload.active is not None:
        src.is_enabled = payload.active
    src.license_terms_note = json.dumps(meta)

    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_data_source_updated",
        resource_type="data_source",
        resource_id=str(src.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return _to_source_response(db, src)


@router.get("/ingestion/jobs", response_model=IngestionJobListResponse)
def list_ingestion_jobs(
    principal: SessionPrincipal = Depends(require_v2_permission("ingestion:read", _READ_ROLES)),
    db: Session = Depends(get_db),
) -> IngestionJobListResponse:
    """List ingestion jobs ordered newest first."""
    _ = principal
    jobs = list(db.scalars(select(IngestionJob).order_by(IngestionJob.id.desc()).limit(100)).all())
    items = [_to_job_response(j) for j in jobs]
    return IngestionJobListResponse(items=items, total=len(items))


@router.post("/ingestion/jobs", response_model=IngestionJobResponse, status_code=status.HTTP_202_ACCEPTED)
def trigger_ingestion_job(
    payload: IngestionTriggerRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("ingestion:write", _INGEST_WRITE_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> IngestionJobResponse:
    """Validate source authorization 100% and queue an ingestion job."""
    resolved_sources: list[DataSource] = []
    for sid_uuid in payload.source_ids:
        src = _resolve_source_by_uuid(db, sid_uuid)
        if src is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Data source '{sid_uuid}' not found.",
            )
        if not src.is_enabled or not src.terms_acknowledged:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Data source '{src.name}' is disabled or lacks license authorization.",
            )
        resolved_sources.append(src)

    now = datetime.now(UTC)
    first_src = resolved_sources[0]
    job = IngestionJob(
        source_id=first_src.id,
        status="queued" if not payload.dry_run else "completed",
        total_records=0,
        accepted_records=0,
        flagged_records=0,
        rejected_records=0,
        summary={
            "mode": payload.mode or "incremental",
            "dry_run": payload.dry_run,
            "reason": payload.reason,
            "source_ids": [str(s) for s in payload.source_ids],
        },
        completed_at=now if payload.dry_run else None,
    )
    db.add(job)
    db.flush()
    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_ingestion_job_triggered",
        resource_type="ingestion_job",
        resource_id=str(job.id),
        after_json={"dry_run": payload.dry_run, "mode": payload.mode or "incremental"},
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return _to_job_response(job)


@router.get("/ingestion/jobs/{job_id}", response_model=IngestionJobResponse)
def get_ingestion_job(
    job_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("ingestion:read", _READ_ROLES)),
    db: Session = Depends(get_db),
) -> IngestionJobResponse:
    """Retrieve one ingestion job by its public UUID."""
    _ = principal
    for job in db.scalars(select(IngestionJob)).all():
        if _job_uuid(job.id) == job_id:
            return _to_job_response(job)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found.")
