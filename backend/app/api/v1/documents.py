"""Document Completeness & Red-Flag Extraction and Property Risk endpoints."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.risk import RiskAgent
from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.core.disclaimers import OCR_DISCLAIMER
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.core.security import encrypt_bytes
from app.db.models.auth import User
from app.db.models.documents import Document, DocumentExtraction
from app.db.models.engagement import ReviewQueue
from app.db.session import get_db
from app.ocr.extractor import extract_document_fields
from app.ocr.pipeline import TesseractOCRProvider
from app.ocr.rules import evaluate_document_completeness
from app.schemas.agents import AgentResult
from app.schemas.risk import DocumentReviewOutput, RiskAgentOutput

router = APIRouter()

ALLOWED_DOC_EXTENSIONS = (".txt", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")


def _uploads_dir() -> Path:
    path = Path(__file__).resolve().parents[3] / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


@router.get("/properties/{property_id}/risk", response_model=AgentResult[RiskAgentOutput])
def get_property_risk(
    property_id: int,
    db: Session = Depends(get_db),
) -> AgentResult[RiskAgentOutput]:
    """Run RiskAgent investigation signals on a property."""
    return RiskAgent().run(db, property_id=property_id, trace_id=get_trace_id())


@router.post("/documents/upload", response_model=DocumentReviewOutput)
async def upload_document(
    file: UploadFile = File(...),
    consent_granted: bool = Form(default=False),
    document_type: str = Form(default="allotment_letter"),
    property_id: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentReviewOutput:
    """Upload a property document after explicit consent, encrypt at rest, and extract fields."""
    if not consent_granted:
        raise AppError(
            code="consent_required",
            message="Explicit user consent is required before uploading documents.",
            status_code=400,
        )

    filename = file.filename or "document.txt"
    if not filename.lower().endswith(ALLOWED_DOC_EXTENSIONS):
        raise AppError(
            code="unsupported_file_type",
            message=f"Supported document extensions: {', '.join(ALLOWED_DOC_EXTENSIONS)}",
            status_code=400,
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise AppError(code="file_too_large", message="Document exceeds 10 MB limit", status_code=413)

    settings = get_settings()
    encrypted = encrypt_bytes(raw_bytes, settings.secret_key)
    storage_file = _uploads_dir() / f"{uuid.uuid4().hex}.enc"
    storage_file.write_bytes(encrypted)

    ocr = TesseractOCRProvider()
    text, base_conf = ocr.extract_text(raw_bytes, filename=filename)
    extracted, inj_detected = extract_document_fields(text, base_confidence=base_conf)
    completeness, missing, red_flags = evaluate_document_completeness(
        extracted, injection_detected=inj_detected
    )

    doc = Document(
        user_id=user.id,
        owner_user_id=user.id,
        property_id=property_id,
        filename=filename[:255],
        content_type=file.content_type or "application/octet-stream",
        document_type=document_type,
        encrypted_storage_path=str(storage_file),
        consent_recorded=True,
        completeness_score=completeness,
        red_flags=red_flags,
        retention_until=datetime.now(UTC) + timedelta(days=90),
    )
    db.add(doc)
    db.flush()

    for field in extracted:
        db.add(
            DocumentExtraction(
                document_id=doc.id,
                field_name=field.field_name,
                field_value=field.field_value,
                ocr_confidence=field.ocr_confidence,
            )
        )

    if red_flags or base_conf < 0.60:
        db.add(
            ReviewQueue(
                item_type="ocr_low_confidence" if base_conf < 0.60 else "document_red_flag",
                reference_id=str(doc.id),
                confidence=base_conf,
                reason="; ".join(red_flags) if red_flags else "Low OCR confidence",
                payload_json={"filename": filename, "completeness": completeness},
                status="pending",
            )
        )

    db.commit()
    return DocumentReviewOutput(
        document_id=doc.id,
        filename=doc.filename,
        document_type=doc.document_type,
        completeness_score=completeness,
        extracted_fields=extracted,
        missing_fields=missing,
        red_flags=red_flags,
        injection_detected=inj_detected,
        limitation_note=OCR_DISCLAIMER,
    )


@router.get("/documents")
def list_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List authenticated user's uploaded documents."""
    docs = db.scalars(
        select(Document)
        .where(Document.owner_user_id == user.id)
        .order_by(Document.id.desc())
    ).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "document_type": d.document_type,
            "completeness_score": d.completeness_score,
            "red_flags": d.red_flags,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Hard-delete authenticated user's uploaded document."""
    doc = db.get(Document, document_id)
    if doc is None or doc.owner_user_id != user.id:
        raise AppError(code="not_found", message="Document not found", status_code=404)

    path = Path(doc.encrypted_storage_path)
    if path.exists():
        path.unlink()

    db.delete(doc)
    db.commit()
    return {"id": document_id, "status": "deleted"}
