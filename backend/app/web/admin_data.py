"""Admin Data blueprint: Ingestion, Market Coverage, Review Queue, Model Registry, and Eval Viewer."""

from datetime import UTC, datetime

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.core.config import get_settings
from app.data_pipeline.coverage import compute_coverage_report
from app.data_pipeline.pipeline import ingest_listings, parse_csv_listings, parse_json_listings
from app.db.models.engagement import EvalRun, ModelRegistry, ReviewQueue
from app.db.models.listings import DataSource
from app.permissions.decorators import require_permission
from app.permissions.policy import record_audit

admin_data_bp = Blueprint("admin_data", __name__, url_prefix="/admin")


def _get_or_create_source(name: str, source_type: str) -> DataSource:
    src: DataSource | None = g.db.scalar(select(DataSource).where(DataSource.name == name))
    if src is None:
        src = DataSource(
            name=name,
            source_type=source_type,
            license_terms_note=f"Admin-managed {source_type} source.",
            terms_acknowledged=True,
            reliability_score=0.80,
            is_enabled=True,
        )
        g.db.add(src)
        g.db.flush()
    return src


@admin_data_bp.route("/ingestion", methods=["GET", "POST"])
@require_permission("admin.data.import")
def ingestion() -> str | WerkzeugResponse:
    if request.method == "POST":
        mode = request.form.get("mode", "manual")
        if mode == "upload":
            file = request.files.get("file")
            if file is None or not file.filename:
                flash("Please choose a .csv or .json file.", "danger")
                return redirect(url_for("admin_data.ingestion"))
            fname = file.filename.lower()
            text = file.read().decode("utf-8-sig")
            try:
                if fname.endswith(".csv"):
                    records = parse_csv_listings(text)
                    src = _get_or_create_source("CSV Admin Upload", "csv")
                elif fname.endswith(".json"):
                    records = parse_json_listings(text)
                    src = _get_or_create_source("JSON Admin Upload", "json")
                else:
                    flash("Only .csv and .json files are supported.", "danger")
                    return redirect(url_for("admin_data.ingestion"))
                job = ingest_listings(g.db, records, source=src, is_synthetic=False)
                record_audit(
                    g.db,
                    actor_user_id=current_user.id,
                    action="admin_ingest_file",
                    resource_type="ingestion_job",
                    resource_id=str(job.id),
                )
                g.db.commit()
                flash(
                    f"Ingested {job.accepted_records} records ({job.flagged_records} flagged, {job.rejected_records} rejected).",
                    "success",
                )
            except Exception as exc:
                g.db.rollback()
                flash(f"Upload failed: {exc}", "danger")
            return redirect(url_for("admin_data.ingestion"))

        # Manual entry
        payload = {
            "title": request.form.get("title", "").strip(),
            "property_type": request.form.get("property_type", "house"),
            "purpose": request.form.get("purpose", "sale"),
            "price": request.form.get("price", "").strip(),
            "area_value": request.form.get("area_value", "").strip(),
            "area_unit": request.form.get("area_unit", "marla"),
            "location": request.form.get("location", "").strip(),
        }
        src = _get_or_create_source("Manual Admin Entry", "manual")
        job = ingest_listings(g.db, [payload], source=src, is_synthetic=False)
        g.db.commit()
        flash(f"Manual entry processed: {job.accepted_records} accepted, {job.rejected_records} rejected.", "success")
        return redirect(url_for("admin_data.ingestion"))

    cov = compute_coverage_report(g.db, stale_days=get_settings().stale_listing_days)
    sources = g.db.scalars(select(DataSource).order_by(DataSource.id)).all()
    return render_template("admin/ingestion.html", coverage=cov, sources=sources)


@admin_data_bp.get("/review-queue")
@require_permission("admin.review_queue.resolve")
def review_queue() -> str:
    items = g.db.scalars(
        select(ReviewQueue)
        .where(ReviewQueue.status == "pending")
        .order_by(ReviewQueue.id.desc())
        .limit(50)
    ).all()
    return render_template("admin/review_queue.html", items=items)


@admin_data_bp.post("/review-queue/<int:item_id>/resolve")
@require_permission("admin.review_queue.resolve")
def resolve_review_item(item_id: int) -> WerkzeugResponse:
    item = g.db.get(ReviewQueue, item_id)
    decision = request.form.get("decision", "approved")
    if item and decision in {"approved", "rejected"}:
        item.status = decision
        item.reviewed_by = current_user.id
        item.reviewed_at = datetime.now(UTC)
        record_audit(
            g.db,
            actor_user_id=current_user.id,
            action=f"review_queue_{decision}",
            resource_type="review_queue",
            resource_id=str(item.id),
        )
        g.db.commit()
        flash(f"Item #{item.id} marked {decision}.", "info")
    return redirect(url_for("admin_data.review_queue"))


@admin_data_bp.get("/models")
@require_permission("admin.models.view")
def models_and_eval() -> str:
    models = g.db.scalars(select(ModelRegistry).order_by(ModelRegistry.id.desc())).all()
    evals = g.db.scalars(select(EvalRun).order_by(EvalRun.id.desc()).limit(10)).all()
    return render_template("admin/models.html", models=models, evals=evals)
