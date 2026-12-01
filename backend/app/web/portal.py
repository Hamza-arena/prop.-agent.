"""Portal blueprint: Dashboard, Discover, Property Detail, Compare, Simulator, Assistant, Documents, Settings."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, logout_user
from sqlalchemy import delete, select, update
from werkzeug.wrappers import Response as WerkzeugResponse

from app.agents.investment import InvestmentAgent
from app.agents.orchestrator import PropAgentOrchestrator
from app.agents.risk import RiskAgent
from app.agents.search import SearchAgent
from app.agents.valuation import ValuationAgent
from app.core.config import get_settings
from app.core.disclaimers import (
    INVESTMENT_DISCLAIMER,
    OCR_DISCLAIMER,
    TAX_RATES_NOTICE,
    VALUATION_DISCLAIMER,
    get_standard_disclaimers,
)
from app.core.security import encrypt_bytes
from app.data_pipeline.coverage import compute_coverage_report
from app.data_pipeline.freshness import is_stale
from app.data_pipeline.normalizers import format_pkr, parse_pkr_amount
from app.db.models.agents import Report, ResearchSession
from app.db.models.analytics import CostProfile, InvestmentScenario
from app.db.models.auth import AuditLog, ConsentRecord, User, UserQuota
from app.db.models.documents import Document, DocumentExtraction
from app.db.models.engagement import Alert, Feedback, ReviewQueue, SavedProperty, SavedSearch
from app.db.models.geo import Location
from app.db.models.listings import ListingSnapshot, Property
from app.db.models.sales import Offer
from app.ocr.extractor import extract_document_fields
from app.ocr.pipeline import TesseractOCRProvider
from app.ocr.rules import evaluate_document_completeness
from app.permissions.decorators import require_permission
from app.permissions.policy import has_permission
from app.reports.builder import render_html_report, render_pdf_report, reports_dir
from app.schemas.agents import SearchFilters
from app.schemas.investment import InvestmentInput
from app.schemas.orchestrator import ResearchRequest
from app.schemas.valuation import ValuationRequest
from app.services.dashboards import build_dashboard_payload, export_dashboard_csv
from app.services.sales import get_customer_waiting_position

portal_bp = Blueprint("portal", __name__)

ALLOWED_DOC_EXTENSIONS = (".txt", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")


def _uploads_dir() -> Path:
    path = Path(__file__).resolve().parents[2] / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


@portal_bp.get("/dashboard")
@require_permission("analytics.dashboard_own")
def dashboard() -> str:
    cov = compute_coverage_report(g.db, stale_days=get_settings().stale_listing_days)
    saved_count = len(
        g.db.scalars(
            select(SavedProperty).where(SavedProperty.user_id == current_user.id)
        ).all()
    )
    alerts_count = len(
        g.db.scalars(
            select(Alert).where(Alert.user_id == current_user.id, Alert.is_read.is_(False))
        ).all()
    )
    quota = g.db.scalar(select(UserQuota).where(UserQuota.user_id == current_user.id))
    city_id = request.args.get("city_id", type=int)
    property_type = (request.args.get("property_type") or "").strip() or None
    dash = build_dashboard_payload(
        g.db,
        user=current_user,
        city_id=city_id,
        property_type=property_type,
    )
    from app.db.models.geo import City

    cities = list(g.db.scalars(select(City).order_by(City.name.asc())).all())
    can_view_offers = has_permission(g.db, current_user, "offers.view_own")
    offer_stmt = select(Offer).order_by(Offer.created_at.desc())
    if can_view_offers and not has_permission(g.db, current_user, "offers.view_all"):
        offer_stmt = offer_stmt.where(
            (Offer.submitted_by_user_id == current_user.id) | (Offer.agent_id == current_user.id)
        )
    recent_offers = list(g.db.scalars(offer_stmt.limit(10)).all()) if can_view_offers else []
    recent_offer_props = {}
    recent_offer_positions = {}
    if recent_offers:
        property_ids = {offer.property_id for offer in recent_offers}
        recent_offer_props = {
            prop.id: prop for prop in g.db.scalars(select(Property).where(Property.id.in_(property_ids))).all()
        }
        for offer in recent_offers:
            position = get_customer_waiting_position(
                g.db, property_id=offer.property_id, user_id=offer.submitted_by_user_id
            )
            if position is not None:
                recent_offer_positions[offer.id] = position
    can_use_assistant = has_permission(g.db, current_user, "ai.research")
    assistant_history = (
        list(g.db.scalars(select(ResearchSession).order_by(ResearchSession.id.desc()).limit(5)).all())
        if can_use_assistant
        else []
    )
    return render_template(
        "portal/dashboard.html",
        coverage=cov,
        saved_count=saved_count,
        alerts_count=alerts_count,
        quota=quota,
        dash=dash,
        cities=cities,
        selected_city_id=city_id,
        selected_type=property_type or "",
        offers=recent_offers,
        props_by_id=recent_offer_props,
        wait_positions=recent_offer_positions,
        can_respond=has_permission(g.db, current_user, "offers.respond"),
        can_view_offers=can_view_offers,
        can_use_assistant=can_use_assistant,
        assistant_history=assistant_history,
    )


@portal_bp.post("/dashboard/assistant")
@require_permission("ai.research")
def dashboard_assistant() -> str:
    query = request.form.get("query", "").strip()
    research_res = None
    error_msg: str | None = None
    if len(query) < 2:
        error_msg = "Please enter at least 2 characters to ask the AI Assistant."
    else:
        try:
            research_res = PropAgentOrchestrator(g.db).run(
                ResearchRequest(query=query),
                trace_id=getattr(g, "trace_id", ""),
            )
        except Exception as exc:
            g.db.rollback()
            current_app.logger.exception("Dashboard AI Assistant failed: %s", exc)
            error_msg = "AI Assistant could not complete this request right now. Please try again."

    history = list(
        g.db.scalars(select(ResearchSession).order_by(ResearchSession.id.desc()).limit(5)).all()
    )
    if request.headers.get("HX-Request") == "true":
        return render_template(
            "portal/_assistant_result.html",
            query=query,
            res=research_res,
            error=error_msg,
            history=history,
        )
    return render_template(
        "portal/assistant.html",
        query=query,
        res=research_res,
        error=error_msg,
        history=history,
    )


@portal_bp.get("/dashboard/export")
@require_permission("analytics.dashboard_own")
def dashboard_export() -> Response:
    city_id = request.args.get("city_id", type=int)
    property_type = (request.args.get("property_type") or "").strip() or None
    dash = build_dashboard_payload(g.db, user=current_user, city_id=city_id, property_type=property_type)
    csv_data = export_dashboard_csv(dash)
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=dashboard_metrics.csv"},
    )


@portal_bp.get("/discover")
@portal_bp.get("/search")
@require_permission("properties.view_public")
def discover() -> str:
    from app.db.models.geo import City

    query = request.args.get("q", "").strip()
    city_name = request.args.get("city", "").strip()
    purpose = request.args.get("purpose", "sale")
    if purpose not in {"sale", "rent", ""}:
        purpose = "sale"
    ptype = request.args.get("property_type", "").strip() or None
    if ptype not in {"house", "plot", "apartment", None}:
        ptype = None
    max_crore_raw = request.args.get("max_crore", "").strip()
    max_price_pkr = int(float(max_crore_raw) * 10_000_000) if max_crore_raw else None
    sort_by = request.args.get("sort_by", "relevance")
    page = max(1, int(request.args.get("page", "1") or "1"))
    limit = 12
    offset = (page - 1) * limit

    filters = SearchFilters(
        purpose=purpose or None,  # type: ignore[arg-type]
        property_type=ptype,  # type: ignore[arg-type]
        max_price_pkr=max_price_pkr,
        location_text=city_name or None,
    )
    res = SearchAgent().run(
        g.db,
        query=query,
        explicit_filters=filters,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        trace_id=getattr(g, "trace_id", ""),
    )
    cities = list(g.db.scalars(select(City).where(City.status == "active").order_by(City.name.asc())).all())
    return render_template(
        "portal/discover.html",
        agent_result=res,
        query=query,
        city=city_name,
        cities=cities,
        purpose=purpose,
        property_type=ptype or "",
        max_crore=max_crore_raw,
        sort_by=sort_by,
        page=page,
        limit=limit,
    )


@portal_bp.get("/properties/<int:property_id>")
@require_permission("properties.view_public")
def property_detail(property_id: int) -> tuple[str, int] | str:
    prop = g.db.get(Property, property_id)
    if prop is None:
        return render_template("errors/error.html", code=404, title="Property Not Found"), 404

    loc = g.db.get(Location, prop.location_id) if prop.location_id else None
    snapshots = g.db.scalars(
        select(ListingSnapshot)
        .where(ListingSnapshot.property_id == prop.id)
        .order_by(ListingSnapshot.observed_at.asc())
    ).all()
    val_res = ValuationAgent().run(
        g.db,
        request=ValuationRequest(property_id=prop.id),
        trace_id=getattr(g, "trace_id", ""),
    )
    risk_res = RiskAgent().run(
        g.db,
        property_id=prop.id,
        trace_id=getattr(g, "trace_id", ""),
        persist_flags=False,
    )
    stale_days = get_settings().stale_listing_days
    return render_template(
        "portal/property_detail.html",
        prop=prop,
        loc=loc,
        price_formatted=format_pkr(prop.price_pkr),
        is_stale_flag=is_stale(prop.last_updated, threshold_days=stale_days),
        snapshots=snapshots,
        val_res=val_res,
        risk_res=risk_res,
        valuation_disclaimer=VALUATION_DISCLAIMER,
    )


@portal_bp.route("/compare", methods=["GET", "POST"])
@require_permission("properties.view_public")
def compare() -> str:
    ids_text = request.values.get("ids", "").strip()
    rows: list[dict[str, Any]] = []
    if ids_text:
        ids = [int(x.strip()) for x in ids_text.split(",") if x.strip().isdigit()][:4]
        if len(ids) >= 2:
            val_agent = ValuationAgent()
            inv_agent = InvestmentAgent()
            stale_days = get_settings().stale_listing_days
            for pid in ids:
                prop = g.db.get(Property, pid)
                if not prop:
                    continue
                loc = g.db.get(Location, prop.location_id) if prop.location_id else None
                v_res = val_agent.run(g.db, request=ValuationRequest(property_id=pid))
                i_res = inv_agent.run(
                    g.db, params=InvestmentInput(property_id=pid, purchase_price_pkr=prop.price_pkr)
                )
                rows.append(
                    {
                        "property_id": pid,
                        "title": prop.title,
                        "location_name": (
                            f"{loc.society} {loc.phase or ''}".strip()
                            if loc
                            else prop.raw_location_text
                        ),
                        "area_label": f"{prop.original_area_value:g} {prop.original_area_unit}",
                        "asking_formatted": format_pkr(prop.price_pkr),
                        "estimate_formatted": (
                            v_res.result.estimate_formatted if v_res.result else "N/A"
                        ),
                        "asking_vs_est": (
                            v_res.result.asking_vs_estimate_pct if v_res.result else None
                        ),
                        "net_yield_pct": i_res.result.net_yield_pct if i_res.result else None,
                        "is_stale": is_stale(prop.last_updated, threshold_days=stale_days),
                    }
                )
        elif ids_text:
            flash("Please provide 2 to 4 valid property IDs separated by commas.", "warning")

    return render_template(
        "portal/compare.html",
        ids_text=ids_text,
        rows=rows,
        disclaimers=get_standard_disclaimers(),
    )


@portal_bp.route("/simulator", methods=["GET", "POST"])
@require_permission("ai.investment_sim")
def simulator() -> str:
    def _pkr(field: str, fallback: int) -> int:
        raw = (request.values.get(field) or "").strip()
        if not raw:
            return fallback
        try:
            return parse_pkr_amount(raw)
        except ValueError:
            try:
                return int(float(raw.replace(",", "")))
            except ValueError:
                return fallback

    def _flt(field: str, fallback: float) -> float:
        raw = (request.values.get(field) or "").strip()
        if not raw:
            return fallback
        try:
            return float(raw.replace(",", ""))
        except ValueError:
            return fallback

    defaults = {
        "purchase_price_pkr": max(1, _pkr("purchase_price_pkr", 40_000_000)),
        "monthly_rent_pkr": max(0, _pkr("monthly_rent_pkr", 180_000)),
        "transaction_cost_pct": max(0.0, _flt("transaction_cost_pct", 8.0)),
        "renovation_cost_pkr": max(0, _pkr("renovation_cost_pkr", 500_000)),
        "annual_maintenance_pkr": max(0, _pkr("annual_maintenance_pkr", 120_000)),
        "annual_property_tax_pkr": max(0, _pkr("annual_property_tax_pkr", 30_000)),
        "vacancy_rate_pct": max(0.0, _flt("vacancy_rate_pct", 8.33)),
        "use_financing": bool(request.values.get("use_financing")),
        "down_payment_pct": max(1.0, _flt("down_payment_pct", 30.0)),
        "annual_interest_rate_pct": max(0.0, _flt("annual_interest_rate_pct", 18.0)),
        "loan_tenure_years": max(1, int(_flt("loan_tenure_years", 15))),
    }
    params = InvestmentInput(**defaults)  # type: ignore[arg-type]
    sim_res = InvestmentAgent().run(g.db, params=params, trace_id=getattr(g, "trace_id", ""))

    if request.method == "POST" and request.form.get("action") == "save":
        name = request.form.get("scenario_name", "").strip() or "Saved Simulation"
        g.db.add(
            InvestmentScenario(
                user_id=current_user.id,
                name=name,
                assumptions_json=params.model_dump(),
                results_json=sim_res.result.model_dump() if sim_res.result else {},
            )
        )
        g.db.commit()
        flash(f"Scenario '{name}' saved.", "success")

    cost_profiles = g.db.scalars(select(CostProfile).order_by(CostProfile.id)).all()
    return render_template(
        "portal/simulator.html",
        defaults=defaults,
        sim_res=sim_res,
        cost_profiles=cost_profiles,
        tax_notice=TAX_RATES_NOTICE,
        disclaimer=INVESTMENT_DISCLAIMER,
        format_pkr=format_pkr,
    )


@portal_bp.route("/assistant", methods=["GET", "POST"])
@require_permission("ai.research")
def assistant() -> str:
    research_res = None
    error_msg: str | None = None
    query = ""
    if request.method == "POST":
        query = request.form.get("query", "").strip()
        if len(query) >= 2:
            try:
                research_res = PropAgentOrchestrator(g.db).run(
                    ResearchRequest(query=query),
                    trace_id=getattr(g, "trace_id", ""),
                )
            except Exception as exc:
                g.db.rollback()
                current_app.logger.exception("Assistant research failed: %s", exc)
                error_msg = "AI Assistant could not complete this request right now. Please try again."
        else:
            error_msg = "Please enter at least 2 characters to ask the AI Assistant."
    history = g.db.scalars(
        select(ResearchSession).order_by(ResearchSession.id.desc()).limit(10)
    ).all()
    return render_template(
        "portal/assistant.html",
        query=query,
        res=research_res,
        error=error_msg,
        history=history,
    )


@portal_bp.post("/assistant/feedback")
@require_permission("ai.research")
def submit_feedback() -> WerkzeugResponse:
    session_id = request.form.get("session_id", type=int)
    rating = request.form.get("rating", type=int) or 1
    reason = request.form.get("reason", "").strip() or None
    g.db.add(Feedback(user_id=current_user.id, session_id=session_id, rating=rating, reason=reason))
    g.db.commit()
    flash("Feedback recorded. Thank you!", "success")
    return redirect(url_for("portal.assistant"))


@portal_bp.route("/documents", methods=["GET", "POST"])
@require_permission("ai.document_review")
def documents() -> str | WerkzeugResponse:
    if request.method == "POST":
        consent = bool(request.form.get("consent_granted"))
        if not consent:
            flash("Explicit user consent is required before uploading a document.", "danger")
            return redirect(url_for("portal.documents"))

        file = request.files.get("file")
        if file is None or not file.filename:
            flash("Please choose a file to upload.", "danger")
            return redirect(url_for("portal.documents"))

        filename = file.filename
        if not filename.lower().endswith(ALLOWED_DOC_EXTENSIONS):
            flash("Unsupported document extension.", "danger")
            return redirect(url_for("portal.documents"))

        raw_bytes = file.read()
        if len(raw_bytes) > 10 * 1024 * 1024:
            flash("Document exceeds 10 MB limit.", "danger")
            return redirect(url_for("portal.documents"))

        doc_key = str(current_app.config["DOCUMENT_ENCRYPTION_KEY"])
        encrypted = encrypt_bytes(raw_bytes, doc_key, purpose="document")
        storage_file = _uploads_dir() / f"{uuid.uuid4().hex}.enc"
        storage_file.write_bytes(encrypted)

        text, base_conf = TesseractOCRProvider().extract_text(raw_bytes, filename=filename)
        extracted, inj_detected = extract_document_fields(text, base_confidence=base_conf)
        completeness, missing, red_flags = evaluate_document_completeness(
            extracted, injection_detected=inj_detected
        )

        doc = Document(
            user_id=current_user.id,
            owner_user_id=current_user.id,
            filename=filename[:255],
            content_type=file.mimetype or "application/octet-stream",
            document_type=request.form.get("document_type", "allotment_letter"),
            encrypted_storage_path=str(storage_file),
            consent_recorded=True,
            completeness_score=completeness,
            red_flags=red_flags,
            retention_until=datetime.now(UTC) + timedelta(days=90),
        )
        g.db.add(doc)
        g.db.flush()
        for field in extracted:
            g.db.add(
                DocumentExtraction(
                    document_id=doc.id,
                    field_name=field.field_name,
                    field_value=field.field_value,
                    ocr_confidence=field.ocr_confidence,
                )
            )
        if red_flags or base_conf < 0.60:
            g.db.add(
                ReviewQueue(
                    item_type="ocr_low_confidence" if base_conf < 0.60 else "document_red_flag",
                    reference_id=str(doc.id),
                    confidence=base_conf,
                    reason="; ".join(red_flags) if red_flags else "Low OCR confidence",
                    payload_json={"filename": filename, "completeness": completeness},
                    status="pending",
                )
            )
        g.db.commit()
        flash(
            f"Document '{filename}' processed (completeness {(completeness * 100):.0f}%, missing: {len(missing)}).",
            "success",
        )
        return redirect(url_for("portal.documents"))

    docs = g.db.scalars(
        select(Document)
        .where(Document.owner_user_id == current_user.id)
        .order_by(Document.id.desc())
    ).all()
    return render_template("portal/documents.html", docs=docs, ocr_disclaimer=OCR_DISCLAIMER)


@portal_bp.post("/documents/<int:document_id>/delete")
@require_permission("ai.document_review")
def delete_document(document_id: int) -> WerkzeugResponse:
    doc = g.db.get(Document, document_id)
    if doc is None or doc.owner_user_id != current_user.id:
        flash("Document not found.", "danger")
        return redirect(url_for("portal.documents"))
    path = Path(doc.encrypted_storage_path)
    if path.exists():
        path.unlink()
    g.db.delete(doc)
    g.db.commit()
    flash("Document deleted permanently.", "info")
    return redirect(url_for("portal.documents"))


@portal_bp.get("/settings")
@require_permission("analytics.reports_own")
def settings() -> str:
    alerts = g.db.scalars(
        select(Alert).where(Alert.user_id == current_user.id).order_by(Alert.id.desc())
    ).all()
    saved_searches = g.db.scalars(
        select(SavedSearch).where(SavedSearch.user_id == current_user.id).order_by(SavedSearch.id.desc())
    ).all()
    reports = g.db.scalars(
        select(Report).where(Report.owner_user_id == current_user.id).order_by(Report.id.desc())
    ).all()
    return render_template(
        "portal/settings.html",
        alerts=alerts,
        saved_searches=saved_searches,
        reports=reports,
    )


@portal_bp.post("/saved-properties")
@require_permission("properties.view_public")
def save_property() -> WerkzeugResponse:
    pid = request.form.get("property_id", type=int)
    if pid:
        g.db.add(SavedProperty(user_id=current_user.id, property_id=pid))
        g.db.commit()
        flash("Property saved to your watchlist.", "success")
    return redirect(request.referrer or url_for("portal.discover"))


@portal_bp.post("/saved-searches")
@require_permission("properties.view_public")
def create_saved_search() -> WerkzeugResponse:
    name = request.form.get("name", "").strip() or "Saved Search"
    filters = {
        k: v
        for k, v in {
            "purpose": request.form.get("purpose"),
            "property_type": request.form.get("property_type") or None,
        }.items()
        if v
    }
    g.db.add(
        SavedSearch(user_id=current_user.id, name=name, filters_json=filters, is_active=True)
    )
    g.db.commit()
    flash(f"Saved search '{name}' created.", "success")
    return redirect(url_for("portal.settings"))


@portal_bp.post("/alerts/<int:alert_id>/read")
@require_permission("analytics.reports_own")
def mark_alert_read(alert_id: int) -> WerkzeugResponse:
    alert = g.db.get(Alert, alert_id)
    if alert and alert.user_id == current_user.id:
        alert.is_read = True
        g.db.commit()
    return redirect(url_for("portal.settings"))


@portal_bp.post("/reports/generate")
@require_permission("analytics.reports_own")
def generate_report() -> WerkzeugResponse:
    title = request.form.get("title", "").strip() or "PropAgent AI Research Report"
    fmt = request.form.get("format", "pdf")
    if fmt not in {"html", "pdf"}:
        fmt = "pdf"
    out_path = reports_dir() / f"report_{uuid.uuid4().hex}.{fmt}"
    if fmt == "pdf":
        out_path.write_bytes(
            render_pdf_report(
                title=title,
                summary="Research summary generated from PropAgent AI workspace.",
                evidence_ids=["prop:1"],
                assumptions=["Standard assumptions"],
                model_versions=["deterministic-v1"],
                trace_id=getattr(g, "trace_id", ""),
            )
        )
    else:
        out_path.write_text(
            render_html_report(
                title=title,
                summary="Research summary generated from PropAgent AI workspace.",
                evidence_ids=["prop:1"],
                assumptions=["Standard assumptions"],
                model_versions=["deterministic-v1"],
                trace_id=getattr(g, "trace_id", ""),
            ),
            encoding="utf-8",
        )
    rep = Report(
        user_id=current_user.id,
        owner_user_id=current_user.id,
        title=title,
        format=fmt,
        storage_path=str(out_path),
        evidence_ids=["prop:1"],
    )
    g.db.add(rep)
    g.db.commit()
    flash("Report generated with standard limitations.", "success")
    return redirect(url_for("portal.settings"))


@portal_bp.get("/reports/<int:report_id>/download")
@require_permission("analytics.reports_own")
def download_report(report_id: int) -> Response | tuple[str, int]:
    rep = g.db.get(Report, report_id)
    if rep is None or rep.owner_user_id != current_user.id:
        return render_template("errors/error.html", code=404, title="Report Not Found"), 404
    path = Path(rep.storage_path)
    if not path.exists():
        return render_template("errors/error.html", code=404, title="Report File Missing"), 404
    mime = "application/pdf" if rep.format == "pdf" else "text/html; charset=utf-8"
    return Response(
        path.read_bytes(),
        mimetype=mime,
        headers={
            "Content-Disposition": f'attachment; filename="propagent_report_{rep.id}.{rep.format}"'
        },
    )


@portal_bp.post("/account/delete-my-data")
@require_permission("analytics.reports_own")
def delete_my_account() -> WerkzeugResponse:
    uid = current_user.id
    g.db.execute(delete(Alert).where(Alert.user_id == uid))
    g.db.execute(delete(SavedProperty).where(SavedProperty.user_id == uid))
    g.db.execute(delete(SavedSearch).where(SavedSearch.user_id == uid))
    g.db.execute(delete(Document).where(Document.owner_user_id == uid))
    g.db.execute(delete(ConsentRecord).where(ConsentRecord.user_id == uid))
    g.db.execute(
        update(AuditLog)
        .where(AuditLog.user_id == uid)
        .values(user_id=None, actor_user_id=None, ip_address=None)
    )
    user = g.db.get(User, uid)
    if user:
        g.db.delete(user)
    g.db.commit()
    logout_user()
    flash("Your account and owned data have been deleted.", "info")
    return redirect(url_for("auth.login"))


@portal_bp.get("/agents")
@require_permission("ai.research")
def agents_overview() -> str:
    recent_sessions = list(
        g.db.scalars(select(ResearchSession).order_by(ResearchSession.id.desc()).limit(10)).all()
    )
    return render_template("portal/agents.html", recent_sessions=recent_sessions)


@portal_bp.get("/reports")
@require_permission("analytics.reports_own")
def reports_index() -> str:
    stmt = select(Report).order_by(Report.id.desc()).limit(50)
    if not has_permission(g.db, current_user, "analytics.reports_all"):
        stmt = stmt.where(Report.owner_user_id == current_user.id)
    reports = list(g.db.scalars(stmt).all())
    return render_template("portal/reports.html", reports=reports)


@portal_bp.get("/api/v1/ai/search")
@require_permission("properties.view_public")
def api_ai_search() -> Response:
    q = request.args.get("q", "").strip()
    purpose = request.args.get("purpose", "sale")
    ptype = request.args.get("property_type", "").strip() or None
    city = request.args.get("city", "").strip() or None
    limit = min(50, max(1, request.args.get("limit", 12, type=int) or 12))
    res = SearchAgent().run(
        g.db,
        query=q,
        explicit_filters=SearchFilters(
            purpose=purpose if purpose in {"sale", "rent"} else None,  # type: ignore[arg-type]
            property_type=ptype if ptype in {"house", "plot", "apartment"} else None,  # type: ignore[arg-type]
            location_text=city,
        ),
        limit=limit,
        trace_id=getattr(g, "trace_id", ""),
    )
    return jsonify(res.model_dump(mode="json"))


@portal_bp.get("/api/v1/ai/valuation/<int:property_id>")
@require_permission("ai.valuation")
def api_ai_valuation(property_id: int) -> tuple[Response, int] | Response:
    prop = g.db.get(Property, property_id)
    if prop is None:
        return jsonify({"error": "Property not found"}), 404
    res = ValuationAgent().run(
        g.db,
        request=ValuationRequest(property_id=prop.id),
        trace_id=getattr(g, "trace_id", ""),
    )
    return jsonify(res.model_dump(mode="json"))


@portal_bp.post("/api/v1/ai/research")
@require_permission("ai.research")
def api_ai_research() -> tuple[Response, int] | Response:
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("query") or request.form.get("query") or "").strip()
    if len(query) < 2:
        return jsonify({"error": "Query must be at least 2 characters"}), 400
    res = PropAgentOrchestrator(g.db).run(
        ResearchRequest(query=query),
        trace_id=getattr(g, "trace_id", ""),
    )
    return jsonify(res.model_dump(mode="json"))


@portal_bp.post("/api/v1/ai/investment")
@require_permission("ai.investment_sim")
def api_ai_investment() -> tuple[Response, int] | Response:
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        price_raw = payload.get("purchase_price_pkr", 40_000_000)
        purchase_price = (
            parse_pkr_amount(str(price_raw))
            if isinstance(price_raw, str) and not price_raw.replace(",", "").isdigit()
            else int(float(str(price_raw).replace(",", "")))
        )
        rent_raw = payload.get("monthly_rent_pkr", 180_000)
        monthly_rent = (
            parse_pkr_amount(str(rent_raw))
            if isinstance(rent_raw, str) and not rent_raw.replace(",", "").isdigit()
            else int(float(str(rent_raw).replace(",", "")))
        )
        params = InvestmentInput(
            property_id=int(payload["property_id"]) if payload.get("property_id") else None,
            purchase_price_pkr=max(1, purchase_price),
            monthly_rent_pkr=max(0, monthly_rent),
            transaction_cost_pct=float(payload.get("transaction_cost_pct", 8.0)),
            renovation_cost_pkr=int(float(payload.get("renovation_cost_pkr", 0))),
            annual_maintenance_pkr=int(float(payload.get("annual_maintenance_pkr", 120_000))),
            annual_property_tax_pkr=int(float(payload.get("annual_property_tax_pkr", 30_000))),
            vacancy_rate_pct=float(payload.get("vacancy_rate_pct", 8.33)),
            use_financing=bool(payload.get("use_financing", False)),
            down_payment_pct=float(payload.get("down_payment_pct", 30.0)),
            annual_interest_rate_pct=float(payload.get("annual_interest_rate_pct", 18.0)),
            loan_tenure_years=int(payload.get("loan_tenure_years", 15)),
        )
    except (ValueError, TypeError) as exc:
        return jsonify({"error": f"Invalid investment parameters: {exc}"}), 400
    res = InvestmentAgent().run(g.db, params=params, trace_id=getattr(g, "trace_id", ""))
    return jsonify(res.model_dump(mode="json"))


@portal_bp.get("/api/v1/ai/risk/<int:property_id>")
@require_permission("properties.view_public")
def api_ai_risk(property_id: int) -> tuple[Response, int] | Response:
    prop = g.db.get(Property, property_id)
    if prop is None:
        return jsonify({"error": "Property not found"}), 404
    res = RiskAgent().run(
        g.db,
        property_id=prop.id,
        trace_id=getattr(g, "trace_id", ""),
        persist_flags=False,
    )
    return jsonify(res.model_dump(mode="json"))


@portal_bp.get("/api/v1/dashboard/metrics")
@require_permission("analytics.dashboard_own")
def api_dashboard_metrics() -> Response:
    city_id = request.args.get("city_id", type=int)
    property_type = (request.args.get("property_type") or "").strip() or None
    dash = build_dashboard_payload(
        g.db,
        user=current_user,
        city_id=city_id,
        property_type=property_type,
    )
    return jsonify(dash)


@portal_bp.get("/api/v1/properties/<int:property_id>/summary")
@require_permission("properties.view_public")
def api_property_summary(property_id: int) -> tuple[Response, int] | Response:
    prop = g.db.get(Property, property_id)
    if prop is None:
        return jsonify({"error": "Property not found"}), 404
    val_res = ValuationAgent().run(
        g.db,
        request=ValuationRequest(property_id=prop.id),
        trace_id=getattr(g, "trace_id", ""),
    )
    risk_res = RiskAgent().run(
        g.db,
        property_id=prop.id,
        trace_id=getattr(g, "trace_id", ""),
        persist_flags=False,
    )
    return jsonify(
        {
            "property": {
                "id": prop.id,
                "title": prop.title,
                "property_type": prop.property_type,
                "purpose": prop.purpose,
                "price_pkr": prop.price_pkr,
                "price_formatted": format_pkr(prop.price_pkr),
                "area_marla": prop.original_area_value,
                "area_sqft": prop.area_sqft,
                "bedrooms": prop.bedrooms,
                "bathrooms": prop.bathrooms,
                "location": prop.raw_location_text,
                "status": prop.status,
            },
            "valuation": val_res.model_dump(mode="json"),
            "risk": risk_res.model_dump(mode="json"),
        }
    )
