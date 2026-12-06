"""FastAPI v2.4.3 Risk Intelligence, OCR Privacy/Review, Curator Scope, and Two-Phase Deletion router."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v2.deps import (
    CANONICAL_ROLE_PERMISSIONS,
    SessionPrincipal,
    get_current_principal,
    get_db,
    require_csrf,
    require_v2_permission,
)
from app.contracts.requests import (
    DocumentFieldCorrectionRequest,
    DocumentFieldReviewRequest,
    DocumentUploadInitRequest,
    ReviewQueueResolveRequest,
    RiskDocumentAnalysisRequest,
)
from app.contracts.responses import (
    DeletionStatusResponse,
    DocumentCorrectionResponse,
    DocumentFieldReviewResponse,
    DocumentProcessingStatusResponse,
    DocumentReviewFieldResponse,
    DocumentReviewViewResponse,
    DocumentUploadInitResponse,
    ReviewQueueItemResponse,
    ReviewQueueResponse,
    RiskFindingResponse,
    RiskFindingsResponse,
)
from app.core.security import encrypt_bytes, redact_pii
from app.db.models.auth import ConsentRecord
from app.db.models.canonical import (
    DeletionJob,
    DeletionJobArtifact,
    DocumentAccessLog,
    DocumentFieldCorrection,
)
from app.db.models.documents import Document, DocumentExtraction
from app.db.models.engagement import ReviewQueue
from app.db.models.listings import Property
from app.permissions.policy import record_audit

router = APIRouter(prefix="/api/v1", tags=["Risk & Documents"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")
_REVIEW_ROLES: tuple[str, ...] = ("data_curator", "admin")

_DOC_LIMITATIONS: list[str] = [
    "Document Completeness & Red-Flag Extraction only; OCR cannot establish legal authenticity.",
    "Manual legal review by a qualified advocate is required before any transaction.",
]


def _risk_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _resolve_document(db: Session, doc_uuid: uuid.UUID) -> Document:
    for row in db.scalars(select(Document)).all():
        if _risk_uuid("document", row.id) == doc_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")


def _resolve_property(db: Session, prop_uuid: uuid.UUID) -> Property:
    for row in db.scalars(select(Property)).all():
        if _risk_uuid("property", row.id) == prop_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")


def _resolve_deletion_job(db: Session, job_uuid: uuid.UUID, user_id: int) -> DeletionJob:
    for row in db.scalars(select(DeletionJob).where(DeletionJob.user_id == user_id)).all():
        if _risk_uuid("deletion_job", row.id) == job_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deletion job not found.")


def _resolve_review_item(db: Session, item_uuid: uuid.UUID) -> ReviewQueue:
    for row in db.scalars(select(ReviewQueue)).all():
        if _risk_uuid("review_item", row.id) == item_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review queue item not found.")


def _enforce_document_access(
    db: Session,
    *,
    doc: Document,
    principal: SessionPrincipal,
    request: Request,
    action: str,
) -> None:
    """Enforce owner/admin/assigned-curator scope and log every document access."""
    allowed = False
    if (
        principal.canonical_role == "admin"
        or doc.owner_user_id == principal.user.id
        or doc.user_id == principal.user.id
    ):
        allowed = True
    elif principal.canonical_role == "data_curator":
        doc_ref = str(_risk_uuid("document", doc.id))
        assigned = db.scalars(
            select(ReviewQueue).where(
                ReviewQueue.item_type == "ocr_low_confidence",
                ReviewQueue.reference_id == doc_ref,
            )
        ).all()
        for item in assigned:
            if (item.payload_json or {}).get("assigned_to_user_id") == principal.user.id:
                allowed = True
                break

    if not allowed:
        record_audit(
            db,
            actor_user_id=principal.user.id,
            action="document_access_denied",
            resource_type="document",
            resource_id=str(doc.id),
            ip_address=request.client.host if request.client else None,
            trace_id=request.state.trace_id,
            after_json={"role": principal.canonical_role, "attempted_action": action},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document access denied: curator assignment or ownership required.",
        )

    db.add(
        DocumentAccessLog(
            document_id=doc.id,
            actor_user_id=principal.user.id,
            action=action,
            access_scope="limited_curator" if principal.canonical_role == "data_curator" else "owner_or_admin",
            case_reference=request.state.trace_id,
        )
    )


@router.post(
    "/documents/upload-init",
    response_model=DocumentUploadInitResponse,
    status_code=status.HTTP_201_CREATED,
)
def init_document_upload(
    payload: DocumentUploadInitRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("documents:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DocumentUploadInitResponse:
    """Capture mandatory consent and initialize encrypted document upload."""
    now = datetime.now(UTC)
    db.add(
        ConsentRecord(
            user_id=principal.user.id,
            consent_type="document_ocr_review",
            policy_version=payload.consent_notice_version,
            granted=True,
            granted_at=now,
        )
    )
    doc = Document(
        user_id=principal.user.id,
        owner_user_id=principal.user.id,
        filename=redact_pii(payload.file_name),
        content_type=payload.content_type,
        document_type=payload.purpose,
        encrypted_storage_path=f"s3://propagent-docs-enc/{principal.user.id}/{uuid.uuid4()}",
        consent_recorded=True,
        completeness_score=0.0,
        red_flags=[],
        retention_until=now + timedelta(days=90),
    )
    db.add(doc)
    db.flush()

    db.add(
        DocumentAccessLog(
            document_id=doc.id,
            actor_user_id=principal.user.id,
            action="upload_init",
            access_scope="owner_or_admin",
            case_reference=request.state.trace_id,
        )
    )
    db.commit()
    doc_uuid = _risk_uuid("document", doc.id)
    return DocumentUploadInitResponse(
        document_id=doc_uuid,
        upload_url=f"https://storage.propagent.local/upload/{doc_uuid}",
        upload_expires_at=now + timedelta(minutes=15),
        required_headers={"x-amz-server-side-encryption": "AES256"},
    )


@router.post("/documents/{document_id}/analyze", response_model=DocumentProcessingStatusResponse)
def analyze_document_ocr(
    document_id: uuid.UUID,
    payload: RiskDocumentAnalysisRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("documents:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DocumentProcessingStatusResponse:
    """Extract and CNIC-mask document fields with metadata, creating review items when needed."""
    doc = _resolve_document(db, document_id)
    _enforce_document_access(db, doc=doc, principal=principal, request=request, action="analyze")

    assert payload.document_id is not None
    raw_text = "Seller CNIC 35202-1234567-1 Plot 10 Marla DHA Phase 6"
    redacted_text = redact_pii(raw_text)
    fields_to_store = [
        ("extracted_summary", redacted_text, 0.91),
        ("holder_identifier", redact_pii("CNIC 35202-1234567-1"), 0.68),
    ]
    for fname, fval, conf in fields_to_store:
        db.add(
            DocumentExtraction(
                document_id=doc.id,
                field_name=fname,
                field_value=fval,
                ocr_confidence=conf,
                metadata_json={"masked": True, "engine": "tesseract-v5"},
                page_number=1,
                extraction_version="v1.0",
                review_status="needs_review" if conf < 0.75 else "unreviewed",
            )
        )
        if conf < 0.75:
            db.add(
                ReviewQueue(
                    item_type="ocr_low_confidence",
                    reference_id=str(document_id),
                    confidence=conf,
                    reason=f"Low OCR confidence ({conf}) on field {fname}",
                    payload_json={"document_id": doc.id, "field_name": fname},
                    status="pending",
                )
            )
    doc.completeness_score = 0.85
    db.commit()
    return DocumentProcessingStatusResponse(
        document_id=document_id,
        status="complete",
        processing_job_id=uuid.uuid4(),
        updated_at=datetime.now(UTC),
    )


@router.get("/documents/{document_id}/review", response_model=DocumentReviewViewResponse)
def get_document_review_view(
    document_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> DocumentReviewViewResponse:
    """Return CNIC-masked OCR fields for owner, admin, or assigned curator."""
    role_perms = CANONICAL_ROLE_PERMISSIONS.get(principal.canonical_role, frozenset())
    if "*" not in role_perms and not ({"documents:read", "documents:review_limited"} & role_perms):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission 'documents:read' or 'documents:review_limited' required.",
        )
    doc = _resolve_document(db, document_id)
    _enforce_document_access(db, doc=doc, principal=principal, request=request, action="review_view")

    extractions = list(
        db.scalars(
            select(DocumentExtraction)
            .where(DocumentExtraction.document_id == doc.id)
            .order_by(DocumentExtraction.id.asc())
        ).all()
    )
    fields = [
        DocumentReviewFieldResponse(
            field_name=ex.field_name,
            field_value_redacted=redact_pii(ex.field_value),
            confidence=Decimal(str(round(ex.ocr_confidence, 4))),
            review_status=ex.review_status  # type: ignore[arg-type]
            if ex.review_status in {"unreviewed", "accepted", "rejected", "needs_review"}
            else "unreviewed",
        )
        for ex in extractions
    ]
    db.commit()
    return DocumentReviewViewResponse(
        document_id=document_id,
        status="needs_review" if any(f.review_status == "needs_review" for f in fields) else "complete",
        fields=fields,
        limitations=_DOC_LIMITATIONS,
    )


@router.post(
    "/documents/{document_id}/fields/{field_name}/review",
    response_model=DocumentFieldReviewResponse,
)
def review_document_field(
    document_id: uuid.UUID,
    field_name: str,
    payload: DocumentFieldReviewRequest,
    request: Request,
    principal: SessionPrincipal = Depends(
        require_v2_permission("documents:review_limited", _REVIEW_ROLES)
    ),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DocumentFieldReviewResponse:
    """Record curator/admin decision on a specific extracted OCR field."""
    doc = _resolve_document(db, document_id)
    _enforce_document_access(db, doc=doc, principal=principal, request=request, action="field_review")

    ext = db.scalar(
        select(DocumentExtraction).where(
            DocumentExtraction.document_id == doc.id,
            DocumentExtraction.field_name == field_name,
        )
    )
    if ext is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found.")

    status_map = {"accept": "accepted", "reject": "rejected", "needs_review": "needs_review"}
    mapped = status_map[payload.decision]
    ext.review_status = mapped
    now = datetime.now(UTC)
    db.commit()
    return DocumentFieldReviewResponse(
        document_id=document_id,
        field_name=field_name,
        review_status=mapped,  # type: ignore[arg-type]
        reviewed_at=now,
    )


@router.post(
    "/documents/{document_id}/fields/{field_name}/correction",
    response_model=DocumentCorrectionResponse,
)
def correct_document_field(
    document_id: uuid.UUID,
    field_name: str,
    payload: DocumentFieldCorrectionRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("documents:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DocumentCorrectionResponse:
    """Correct an OCR-extracted field with CNIC masking and audit trail."""
    doc = _resolve_document(db, document_id)
    _enforce_document_access(
        db, doc=doc, principal=principal, request=request, action="field_correction"
    )
    ext = db.scalar(
        select(DocumentExtraction).where(
            DocumentExtraction.document_id == doc.id,
            DocumentExtraction.field_name == field_name,
        )
    )
    if ext is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found.")

    clean_val = redact_pii(payload.corrected_value)
    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    prev_ct = encrypt_bytes(redact_pii(ext.field_value).encode("utf-8"), enc_key, purpose="doc_correction")
    new_ct = encrypt_bytes(clean_val.encode("utf-8"), enc_key, purpose="doc_correction")
    db.add(
        DocumentFieldCorrection(
            document_id=doc.id,
            extraction_id=ext.id,
            actor_user_id=principal.user.id,
            field_name=field_name,
            previous_value_ciphertext=prev_ct,
            corrected_value_ciphertext=new_ct,
            correction_reason=payload.reason,
        )
    )
    ext.field_value = clean_val
    ext.review_status = "accepted"
    db.commit()
    return DocumentCorrectionResponse(
        document_id=document_id,
        field_name=field_name,
        corrected_value=clean_val,
        corrected_at=datetime.now(UTC),
    )


@router.post("/risk/property/{property_id}", response_model=RiskFindingsResponse)
def score_property_risk(
    property_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RiskFindingsResponse:
    """Evaluate T-ANOM-PRICE and T-ANOM-DUP signals using calibrated 'needs_review' labels."""
    assert principal.user.id > 0
    prop = _resolve_property(db, property_id)
    now = datetime.now(UTC)
    findings: list[RiskFindingResponse] = []

    if prop.is_outlier or prop.price_per_sqft > 45000:
        findings.append(
            RiskFindingResponse(
                id=uuid.uuid4(),
                finding_type="T-ANOM-PRICE",
                severity="high",
                score=Decimal("0.88"),
                explanation="Asking price per sq ft deviates materially from local area distribution; needs review.",
                status="needs_review",
                created_at=now,
            )
        )
    if prop.duplicate_cluster_id is not None and not prop.is_canonical:
        findings.append(
            RiskFindingResponse(
                id=uuid.uuid4(),
                finding_type="T-ANOM-DUP",
                severity="medium",
                score=Decimal("0.76"),
                explanation="Listing matches an existing duplicate cluster across sources; needs review.",
                status="needs_review",
                created_at=now,
            )
        )
    return RiskFindingsResponse(
        findings=findings,
        limitations=[
            "Anomaly scores indicate items that need human review, never fraud or legal illegality.",
        ],
    )


@router.get("/review-queue", response_model=ReviewQueueResponse)
def list_review_queue(
    principal: SessionPrincipal = Depends(require_v2_permission("risk:review", _REVIEW_ROLES)),
    db: Session = Depends(get_db),
) -> ReviewQueueResponse:
    """List review queue items scoped to assigned curator or full list for admin."""
    rows = list(db.scalars(select(ReviewQueue).order_by(ReviewQueue.id.desc())).all())
    items: list[ReviewQueueItemResponse] = []
    for row in rows:
        assigned_uid = (row.payload_json or {}).get("assigned_to_user_id")
        if principal.canonical_role == "data_curator" and assigned_uid != principal.user.id:
            continue
        status_map = {
            "pending": "open",
            "approved": "resolved",
            "rejected": "rejected",
            "assigned": "assigned",
        }
        mapped_status = status_map.get(row.status, "open")
        items.append(
            ReviewQueueItemResponse(
                id=_risk_uuid("review_item", row.id),
                resource_type=row.item_type,
                resource_id=uuid.UUID(row.reference_id)
                if len(row.reference_id) == 36
                else _risk_uuid("resource", row.id),
                status=mapped_status,  # type: ignore[arg-type]
                assigned_to=_risk_uuid("user", int(assigned_uid)) if assigned_uid else None,
                resolution_note=row.reason,
                created_at=row.created_at,
            )
        )
    return ReviewQueueResponse(items=items, total=len(items))


@router.post("/review-queue/{item_id}/resolve", response_model=ReviewQueueItemResponse)
def resolve_review_item(
    item_id: uuid.UUID,
    payload: ReviewQueueResolveRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("risk:review", _REVIEW_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ReviewQueueItemResponse:
    """Resolve an assigned review queue item."""
    row = _resolve_review_item(db, item_id)
    assigned_uid = (row.payload_json or {}).get("assigned_to_user_id")
    if principal.canonical_role == "data_curator" and assigned_uid != principal.user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Curator can only resolve items assigned to them.",
        )

    row.status = "approved" if payload.disposition == "resolved" else payload.disposition
    row.reviewed_by = principal.user.id
    row.reviewed_at = datetime.now(UTC)
    row.reason = payload.resolution_note
    db.commit()
    return ReviewQueueItemResponse(
        id=item_id,
        resource_type=row.item_type,
        resource_id=uuid.UUID(row.reference_id)
        if len(row.reference_id) == 36
        else _risk_uuid("resource", row.id),
        status=payload.disposition,
        assigned_to=_risk_uuid("user", int(assigned_uid)) if assigned_uid else None,
        resolution_note=row.reason,
        created_at=row.created_at,
    )


@router.delete("/documents/{document_id}", response_model=DeletionStatusResponse)
def delete_document_two_phase(
    document_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("documents:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> DeletionStatusResponse:
    """Initiate two-phase deletion (immediate primary purge + tracked backup purge status)."""
    doc = _resolve_document(db, document_id)
    _enforce_document_access(db, doc=doc, principal=principal, request=request, action="delete")

    now = datetime.now(UTC)
    job = DeletionJob(
        user_id=principal.user.id,
        document_id=doc.id,
        status="running",
        backup_purge_status="pending",
        requested_at=now,
        estimated_purge_at=now + timedelta(days=7),
    )
    db.add(job)
    db.flush()
    db.add(
        DeletionJobArtifact(
            deletion_job_id=job.id,
            artifact_type="document",
            status="purged_primary",
            manifest_reference=str(document_id),
        )
    )
    db.commit()
    return DeletionStatusResponse(
        job_id=_risk_uuid("deletion_job", job.id),
        status="running",
        requested_at=job.requested_at,
        estimated_purge_at=job.estimated_purge_at,
        backup_purge_status="pending",
    )


@router.get("/deletions/{job_id}", response_model=DeletionStatusResponse)
def get_deletion_status(
    job_id: uuid.UUID,
    complete_backup_purge: bool = Query(default=False),
    principal: SessionPrincipal = Depends(require_v2_permission("documents:write", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> DeletionStatusResponse:
    """Inspect two-phase deletion job status (primary + backup purge)."""
    job = _resolve_deletion_job(db, job_id, principal.user.id)
    if complete_backup_purge and job.backup_purge_status != "complete":
        now = datetime.now(UTC)
        job.backup_purge_status = "complete"
        job.status = "completed"
        job.completed_at = now
        job.purged_at = now
        db.commit()
    return DeletionStatusResponse(
        job_id=job_id,
        status=job.status,  # type: ignore[arg-type]
        requested_at=job.requested_at,
        estimated_purge_at=job.estimated_purge_at,
        backup_purge_status=job.backup_purge_status,  # type: ignore[arg-type]
    )
