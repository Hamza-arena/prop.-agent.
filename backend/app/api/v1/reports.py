"""Research report generation and download endpoints (HTML + PDF)."""

import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.errors import AppError
from app.core.logging import get_trace_id
from app.db.models.agents import Report
from app.db.models.auth import User
from app.db.session import get_db
from app.reports.builder import render_html_report, render_pdf_report, reports_dir

router = APIRouter(prefix="/reports")


class CreateReportRequest(BaseModel):
    """Generate a downloadable HTML or PDF research report."""

    title: str = Field(default="PropAgent AI Research Report", min_length=3, max_length=255)
    summary: str = Field(min_length=5)
    format: Literal["html", "pdf"] = "html"
    session_id: int | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    model_versions: list[str] = Field(default_factory=lambda: ["deterministic-v1"])
    recommendations: list[dict[str, Any]] = Field(default_factory=list)


@router.post("")
def create_report(
    payload: CreateReportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate and persist an HTML or PDF research report."""
    trace_id = get_trace_id()
    out_dir = reports_dir()
    file_id = uuid.uuid4().hex
    ext = payload.format
    out_path = out_dir / f"report_{file_id}.{ext}"

    if ext == "pdf":
        pdf_bytes = render_pdf_report(
            title=payload.title,
            summary=payload.summary,
            evidence_ids=payload.evidence_ids,
            assumptions=payload.assumptions,
            model_versions=payload.model_versions,
            trace_id=trace_id,
        )
        out_path.write_bytes(pdf_bytes)
    else:
        html_str = render_html_report(
            title=payload.title,
            summary=payload.summary,
            evidence_ids=payload.evidence_ids,
            assumptions=payload.assumptions,
            model_versions=payload.model_versions,
            recommendations=payload.recommendations,
            trace_id=trace_id,
        )
        out_path.write_text(html_str, encoding="utf-8")

    report = Report(
        user_id=user.id,
        owner_user_id=user.id,
        session_id=payload.session_id,
        title=payload.title,
        format=ext,
        storage_path=str(out_path),
        evidence_ids=payload.evidence_ids,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "title": report.title,
        "format": report.format,
        "download_url": f"/api/v1/reports/{report.id}/download",
        "created_at": report.created_at.isoformat(),
    }


@router.get("")
def list_reports(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List authenticated user's generated reports."""
    rows = db.scalars(
        select(Report).where(Report.owner_user_id == user.id).order_by(Report.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "format": r.format,
            "evidence_ids": r.evidence_ids,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download authenticated user's HTML or PDF report."""
    report = db.get(Report, report_id)
    if report is None or report.owner_user_id != user.id:
        raise AppError(code="not_found", message="Report not found", status_code=404)

    path = Path(report.storage_path)
    if not path.exists():
        raise AppError(code="not_found", message="Report file missing", status_code=404)

    media_type = "application/pdf" if report.format == "pdf" else "text/html; charset=utf-8"
    return Response(
        content=path.read_bytes(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="propagent_report_{report.id}.{report.format}"'
        },
    )
