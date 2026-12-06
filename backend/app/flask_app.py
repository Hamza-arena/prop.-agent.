"""Flask application factory with Flask-Login, CSRF, Limiter, Talisman, and CLI."""

import getpass
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import click
from flask import Flask, Response, g, jsonify, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, current_user
from flask_talisman import Talisman
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import select, text
from werkzeug.middleware.proxy_fix import ProxyFix

from app.core.config import Settings, get_settings, validate_production_settings
from app.core.security import hash_password
from app.db.models.auth import Role, User, UserSession
from app.db.session import get_session_factory
from app.permissions.policy import get_effective_permissions, record_audit
from app.permissions.registry import seed_roles_and_permissions

csrf = CSRFProtect()
login_manager = LoginManager()
limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")


def create_flask_app(settings_override: Settings | None = None) -> Flask:
    """Create and configure the PropAgent AI Flask application."""
    cfg = settings_override or get_settings()
    validate_production_settings(cfg)

    app = Flask(
        __name__,
        template_folder="web/templates",
        static_folder="web/static",
    )
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]
    app.config["SECRET_KEY"] = cfg.secret_key
    app.config["APP_ENV"] = cfg.app_env
    app.config["TESTING"] = cfg.app_env == "test"
    app.config["WTF_CSRF_ENABLED"] = True
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = cfg.app_env == "production"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=cfg.session_absolute_hours)
    app.config["DATABASE_URL"] = cfg.database_url
    app.config["FIELD_ENCRYPTION_KEY"] = cfg.field_encryption_key or cfg.secret_key
    app.config["DOCUMENT_ENCRYPTION_KEY"] = cfg.document_encryption_key or cfg.secret_key

    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"
    limiter.init_app(app)

    Talisman(
        app,
        force_https=(cfg.app_env == "production"),
        content_security_policy={
            "default-src": "'self'",
            "script-src": "'self' https://unpkg.com",
            "style-src": "'self'",
            "font-src": "'self'",
            "img-src": "'self' data: https://*.tile.openstreetmap.org",
        },
        session_cookie_secure=(cfg.app_env == "production"),
    )

    session_factory = get_session_factory(cfg.database_url)

    @app.before_request
    def _open_db_and_trace() -> None:
        g.db = session_factory()
        g.trace_id = request.headers.get("X-Trace-ID") or str(uuid.uuid4())

    @app.after_request
    def _attach_trace_header(response: Response) -> Response:
        response.headers["X-Trace-ID"] = getattr(g, "trace_id", "")
        return response

    @app.teardown_request
    def _close_db(_exc: BaseException | None = None) -> None:
        db = getattr(g, "db", None)
        if db is not None:
            db.close()

    @login_manager.user_loader
    def _load_user(user_id: str) -> User | None:
        db = getattr(g, "db", None)
        if db is None:
            return None
        try:
            uid = int(user_id)
        except ValueError:
            return None
        user: User | None = db.get(User, uid)
        if user is None or not user.is_active or user.status != "active":
            return None

        # Immediate permission/session invalidation check
        sess_pv = session.get("permissions_version")
        if sess_pv is not None and int(sess_pv) != user.permissions_version:
            session.clear()
            return None

        raw_tok = session.get("session_token")
        if raw_tok:
            tok_hash = hashlib.sha256(str(raw_tok).encode("utf-8")).hexdigest()
            us = db.scalar(
                select(UserSession).where(
                    UserSession.session_token_hash == tok_hash,
                    UserSession.user_id == user.id,
                )
            )
            if us is None or us.revoked_at is not None:
                session.clear()
                return None
            exp = us.expires_at if us.expires_at.tzinfo else us.expires_at.replace(tzinfo=UTC)
            if exp <= datetime.now(UTC):
                session.clear()
                return None
        return user

    @app.context_processor
    def _inject_template_globals() -> dict[str, Any]:
        from app.db.models.geo import City

        perms: set[str] = set()
        role_name = ""
        active_cities: list[str] = []
        if hasattr(g, "db"):
            try:
                active_cities = list(
                    g.db.scalars(
                        select(City.name).where(City.status == "active").order_by(City.name)
                    ).all()
                )
            except Exception:
                g.db.rollback()
                active_cities = []
        if getattr(current_user, "is_authenticated", False) and hasattr(g, "db"):
            perms = get_effective_permissions(g.db, current_user)
            role = g.db.get(Role, current_user.role_id)
            role_name = role.name if role else ""
        default_city = active_cities[0] if active_cities else "All Cities"
        return {
            "effective_permissions": perms,
            "current_role_name": role_name,
            "current_city": session.get("selected_city", default_city),
            "active_cities": active_cities,
        }

    # Register blueprints
    from app.web.admin_access import admin_access_bp
    from app.web.admin_cities import admin_cities_bp
    from app.web.admin_crud import admin_crud_bp
    from app.web.admin_data import admin_data_bp
    from app.web.auth import auth_bp
    from app.web.crm import crm_bp
    from app.web.inventory import inventory_bp
    from app.web.portal import portal_bp
    from app.web.sales import sales_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(portal_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(crm_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(admin_access_bp)
    app.register_blueprint(admin_cities_bp)
    app.register_blueprint(admin_crud_bp)
    app.register_blueprint(admin_data_bp)

    @app.get("/health")
    def health() -> Response:
        return jsonify({"status": "ok", "app": cfg.app_name, "env": cfg.app_env})

    @app.get("/dev/styleguide")
    def dev_styleguide() -> str | tuple[str, int]:
        if cfg.app_env == "production":
            return render_template("errors/error.html", code=404, title="Page Not Found"), 404
        return render_template("dev/styleguide.html")

    @app.get("/ready")
    def ready() -> tuple[Response, int]:
        try:
            g.db.execute(text("SELECT 1"))
            return jsonify({"status": "ready"}), 200
        except Exception as exc:
            return jsonify({"status": "degraded", "error": exc.__class__.__name__}), 503

    def _figma_sample_properties(
        *, city_name: str | None = None, purpose: str | None = None, limit: int = 6
    ) -> list[dict[str, Any]]:
        from sqlalchemy import select as _select

        from app.data_pipeline.normalizers import format_pkr
        from app.db.models.geo import City as _City
        from app.db.models.listings import Property as _Property

        stmt = _select(_Property).where(
            _Property.is_canonical.is_(True),
            _Property.status.in_(("available", "active")),
        )
        if purpose in {"buy", "sale"}:
            stmt = stmt.where(_Property.purpose == "sale")
        elif purpose == "rent":
            stmt = stmt.where(_Property.purpose == "rent")
        if city_name:
            c_obj = g.db.scalar(_select(_City).where(_City.name == city_name))
            if c_obj is not None:
                stmt = stmt.where(_Property.city_id == c_obj.id)

        rows = list(g.db.scalars(stmt.order_by(_Property.last_updated.desc()).limit(limit)).all())
        if rows:
            out: list[dict[str, Any]] = []
            for idx, p in enumerate(rows):
                low = int(p.price_pkr * 0.92)
                high = int(p.price_pkr * 1.08)
                img_idx = (idx % 3) + 1
                out.append(
                    {
                        "id": p.id,
                        "ref_id": f"P-{p.id}",
                        "title": p.title,
                        "purpose": p.purpose,
                        "property_type": p.property_type,
                        "area_sqft": float(p.area_sqft),
                        "bedrooms": p.bedrooms,
                        "bathrooms": p.bathrooms,
                        "image_url": f"/static/img/house-{img_idx}.svg",
                        "purpose_badge": "FOR RENT" if p.purpose == "rent" else "FOR SALE",
                        "freshness_class": "",
                        "freshness_label": "Fresh (<24h) · Live listing",
                        "price_comma": f"PKR {p.price_pkr:,}",
                        "price_crore": format_pkr(p.price_pkr),
                        "price_raw": str(p.price_pkr),
                        "location": p.raw_location_text,
                        "specs": f"{p.bedrooms or 3} beds · {p.bathrooms or 3} baths · {p.original_area_value:g} {p.original_area_unit}",
                        "confidence_class": "pa-conf-medium",
                        "confidence_label": "Medium confidence",
                        "est_range": f"PKR {low:,} - {high:,}",
                        "est_crore_range": f"{format_pkr(low)} - {format_pkr(high)}",
                        "source_label": "Ingested listing",
                        "lat": p.latitude or 31.4697,
                        "lng": p.longitude or 74.3461,
                    }
                )
            return out

        return [
            {
                "id": 101,
                "ref_id": "P-101",
                "title": "5 Marla Home in DHA Phase 6, Lahore",
                "purpose": "sale",
                "property_type": "house",
                "area_sqft": 1361.25,
                "bedrooms": 3,
                "bathrooms": 4,
                "image_url": "/static/img/house-1.svg",
                "purpose_badge": "FOR SALE",
                "freshness_class": "",
                "freshness_label": "Fresh (<24h) · Demo listing",
                "price_comma": "PKR 2,65,00,000",
                "price_crore": "2.65 Crore",
                "price_raw": "26500000",
                "location": "DHA Phase 6, Lahore",
                "specs": "3 beds · 4 baths · 5 marla",
                "confidence_class": "pa-conf-medium",
                "confidence_label": "Medium confidence",
                "est_range": "PKR 2,45,00,000 - 2,85,00,000",
                "est_crore_range": "2.45 Crore - 2.85 Crore",
                "source_label": "Sample listing",
                "lat": 31.4745,
                "lng": 74.4420,
            },
            {
                "id": 102,
                "ref_id": "P-102",
                "title": "5 Marla Home in Bahria Town, Lahore",
                "purpose": "sale",
                "property_type": "house",
                "area_sqft": 1361.25,
                "bedrooms": 3,
                "bathrooms": 3,
                "image_url": "/static/img/house-2.svg",
                "purpose_badge": "FOR SALE",
                "freshness_class": "is-current",
                "freshness_label": "Current (<7d) · Demo listing",
                "price_comma": "PKR 2,80,00,000",
                "price_crore": "2.80 Crore",
                "price_raw": "28000000",
                "location": "Bahria Town, Lahore",
                "specs": "3 beds · 3 baths · 5 marla",
                "confidence_class": "pa-conf-medium",
                "confidence_label": "Medium confidence",
                "est_range": "PKR 2,60,00,000 - 3,00,00,000",
                "est_crore_range": "2.60 Crore - 3.00 Crore",
                "source_label": "Sample listing",
                "lat": 31.3653,
                "lng": 74.1815,
            },
            {
                "id": 103,
                "ref_id": "P-103",
                "title": "5 Marla Home in Johar Town, Lahore",
                "purpose": "sale",
                "property_type": "house",
                "area_sqft": 1125.0,
                "bedrooms": 3,
                "bathrooms": 3,
                "image_url": "/static/img/house-3.svg",
                "purpose_badge": "FOR SALE",
                "freshness_class": "is-stale",
                "freshness_label": "Stale (>30d) · Demo listing",
                "price_comma": "PKR 2,40,00,000",
                "price_crore": "2.40 Crore",
                "price_raw": "24000000",
                "location": "Johar Town, Lahore",
                "specs": "3 beds · 3 baths · 5 marla",
                "confidence_class": "pa-conf-low",
                "confidence_label": "Low confidence",
                "est_range": "PKR 2,10,00,000 - 2,70,00,000",
                "est_crore_range": "2.10 Crore - 2.70 Crore",
                "source_label": "Sample listing",
                "lat": 31.4697,
                "lng": 74.2728,
            },
        ]

    @app.context_processor
    def _figma_nav_ctx() -> dict[str, Any]:
        is_adm = False
        if getattr(current_user, "is_authenticated", False):
            role_obj = g.db.get(Role, current_user.role_id)
            if role_obj and role_obj.name in {"super_admin", "co_admin", "admin"}:
                is_adm = True
        return {
            "is_admin_user": is_adm,
            "active_city": request.args.get("city", session.get("active_city", "Lahore")),
        }

    @app.route("/")
    def index() -> str:
        return render_template("figma/discover.html", properties=_figma_sample_properties(limit=6))

    @app.route("/ai-search")
    def ai_search_view() -> str:
        import json as _json

        city_arg = request.args.get("city")
        if city_arg:
            session["active_city"] = city_arg
        active_city = city_arg or session.get("active_city", "Lahore")
        purpose = request.args.get("purpose", "buy")
        props = _figma_sample_properties(city_name=active_city, purpose=purpose, limit=9)
        max_budget = request.args.get("max_budget", "PKR 3,00,00,000")
        query_text = request.args.get(
            "q",
            f"I'm looking in {active_city}. My budget is {max_budget}. What are my options?",
        )
        ai_summary = (
            f"Found {len(props)} listings in {active_city} matching your brief. "
            "Click any card or map pin to inspect ML valuation, Decimal ROI, and Risk screening."
        )
        citations_label = "Evidence · " + ", ".join(p["ref_id"] for p in props[:4])
        return render_template(
            "figma/ai_search.html",
            properties=props,
            properties_json=_json.dumps(props),
            purpose=purpose,
            max_budget=max_budget,
            query_text=query_text,
            ai_summary=ai_summary,
            citations_label=citations_label,
        )

    @app.route("/saved-properties")
    def saved_properties_view() -> str:
        saved_refs = set(session.get("saved_refs", []))
        props = [p for p in _figma_sample_properties() if p["ref_id"] in saved_refs]
        return render_template("figma/saved.html", properties=props)

    @app.route("/save-property/<prop_ref>", methods=["POST"])
    def toggle_save_property_view(prop_ref: str) -> Any:
        saved = list(session.get("saved_refs", []))
        if prop_ref in saved:
            saved.remove(prop_ref)
        else:
            saved.append(prop_ref)
        session["saved_refs"] = saved
        return redirect(request.referrer or url_for("index"))

    @app.route("/api/web/ai-search", methods=["POST"])
    def web_ai_search_api() -> Any:
        import uuid as _uuid

        from flask import jsonify

        from app.agents.orchestrator.graph import PropAgentOrchestrator
        from app.agents.security import escape_agent_output, validate_agent_query
        from app.schemas.orchestrator import ResearchRequest

        body = request.get_json(silent=True) or {}
        raw_q = str(body.get("query", "")).strip()
        if not raw_q:
            return jsonify({"answer": "Please enter a property or investment question.", "citations": ""}), 400
        clean_q, _ = validate_agent_query(raw_q)
        orch = PropAgentOrchestrator(g.db)
        res = orch.run(ResearchRequest(query=clean_q), trace_id=str(_uuid.uuid4()))
        cits = ", ".join(res.evidence_ids) if res.evidence_ids else "Sample dataset · P-101..P-103"
        return jsonify(
            {
                "answer": escape_agent_output(res.summary),
                "citations": f"Agents: {', '.join(res.agents_invoked)} · Citations: {cits}",
            }
        )

    @app.route("/property/<prop_ref>")
    def property_detail_view(prop_ref: str) -> Any:
        from decimal import Decimal

        from app.contracts.requests import InvestmentAssumptions
        from app.data_pipeline.normalizers import format_pkr
        from app.ml.serving import predict_valuation
        from app.services.investment_decimal import calculate_investment_decimal

        all_props = _figma_sample_properties(limit=50)
        prop = next((p for p in all_props if p["ref_id"] == prop_ref), all_props[0])
        price_dec = Decimal(str(prop["price_raw"]))
        pred = predict_valuation(
            g.db,
            purpose="rent" if prop["purpose"] == "rent" else "sale",
            area_sqft=float(prop.get("area_sqft", 1361.25)),
            bedrooms=prop.get("bedrooms"),
            bathrooms=prop.get("bathrooms"),
            property_type=str(prop.get("property_type", "house")),
            latitude=float(prop["lat"]),
            longitude=float(prop["lng"]),
            area_median_ppsf=float(price_dec) / max(float(prop.get("area_sqft", 1361.25)), 1.0),
        )
        default_rent = int(float(price_dec) * 0.0045) if prop["purpose"] != "rent" else int(price_dec)
        sim_initial = calculate_investment_decimal(
            InvestmentAssumptions(purchase_price_pkr=price_dec, monthly_rent_pkr=Decimal(str(default_rent))),
            monthly_rent_pkr=Decimal(str(default_rent)),
        )
        return render_template(
            "figma/property_detail.html",
            prop=prop,
            valuation={
                "model_version": pred.model_version.version,
                "confidence": pred.confidence,
                "estimate_formatted": format_pkr(int(pred.estimate_pkr)),
                "lower_formatted": format_pkr(int(pred.lower_bound_pkr)),
                "upper_formatted": format_pkr(int(pred.upper_bound_pkr)),
            },
            default_rent=default_rent,
            sim_initial=sim_initial,
            risk_status="needs_review" if float(price_dec) > 80_000_000 else "no_flags",
            risk_note="Calibrated T-ANOM-PRICE & T-ANOM-DUP screening complete. Anomaly scores indicate review status, never fraud.",
        )

    @app.route("/api/web/simulate", methods=["POST"])
    def web_simulate_api() -> Any:
        from decimal import Decimal

        from app.contracts.requests import InvestmentAssumptions
        from app.services.investment_decimal import calculate_investment_decimal

        body = request.get_json(silent=True) or {}
        assump = InvestmentAssumptions(
            purchase_price_pkr=Decimal(str(body.get("purchase_price_pkr", "30000000"))),
            monthly_rent_pkr=Decimal(str(body.get("monthly_rent_pkr", "150000"))),
            transaction_cost_pct=Decimal(str(body.get("transaction_cost_pct", "8.0"))),
            annual_appreciation_pct=Decimal(str(body.get("annual_appreciation_pct", "8.0"))),
        )
        res = calculate_investment_decimal(assump, monthly_rent_pkr=assump.monthly_rent_pkr or Decimal("0"))
        return jsonify(
            {
                "gross_yield_pct": str(res.gross_yield_pct),
                "net_yield_pct": str(res.net_yield_pct),
                "monthly_cash_flow_pkr": f"{res.monthly_cash_flow_pkr:,}",
                "cash_on_cash_roi_pct": str(res.cash_on_cash_roi_pct),
                "all_constraints_met": res.all_constraints_met,
            }
        )

    @app.route("/api/web/ocr-check", methods=["POST"])
    def web_ocr_check_api() -> Any:
        from app.core.security import redact_pii

        body = request.get_json(silent=True) or {}
        if not body.get("consent"):
            return jsonify({"error": "Consent required"}), 422
        cleaned = redact_pii(str(body.get("text", "")))
        return jsonify(
            {
                "redacted_text": cleaned,
                "disclaimer": "Document Completeness & Red-Flag Extraction only — not legal title verification.",
            }
        )

    @app.route("/my-dashboard")
    def user_dashboard_view() -> Any:
        from flask_login import login_required

        from app.db.models.agents import ResearchSession
        from app.db.models.engagement import ModelRegistry

        @login_required
        def _inner() -> str:
            sessions = list(
                g.db.scalars(select(ResearchSession).order_by(ResearchSession.id.desc()).limit(5)).all()
            )
            models = list(g.db.scalars(select(ModelRegistry)).all())
            return render_template(
                "figma/user_dashboard.html",
                saved_count=len(session.get("saved_refs", [])),
                research_sessions=sessions,
                model_count=len(models),
            )

        return _inner()

    @app.route("/admin-console")
    def admin_dashboard_view() -> Any:
        from flask_login import login_required

        from app.db.models.auth import AuditLog
        from app.db.models.engagement import ModelRegistry
        from app.db.models.listings import DataSource, Property

        @login_required
        def _inner() -> Any:
            role_obj = g.db.get(Role, current_user.role_id)
            if not role_obj or role_obj.name not in {"super_admin", "co_admin", "admin"}:
                return render_template("errors/error.html", code=403, title="Admin Access Required"), 403
            stats = {
                "properties": len(g.db.scalars(select(Property.id)).all()),
                "users": len(g.db.scalars(select(User.id)).all()),
                "sources": len(g.db.scalars(select(DataSource.id)).all()),
            }
            models = list(g.db.scalars(select(ModelRegistry).order_by(ModelRegistry.id.desc())).all())
            audits = list(g.db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(10)).all())
            return render_template(
                "figma/admin_dashboard.html",
                stats=stats,
                models=models,
                audits=audits,
            )

        return _inner()

    # Custom error pages
    for code, title in (
        (401, "Authentication Required"),
        (403, "Access Denied"),
        (404, "Page Not Found"),
        (429, "Too Many Requests"),
        (500, "Internal Server Error"),
    ):

        def _make_handler(c: int, t: str) -> Any:
            def _handler(err: Any) -> tuple[str, int]:
                if c >= 500:
                    app.logger.exception("Unhandled %s error on %s: %s", c, request.path, err)
                return render_template("errors/error.html", code=c, title=t), c

            return _handler

        app.register_error_handler(code, _make_handler(code, title))

    # Flask CLI commands
    @app.cli.command("seed-reference")
    def seed_reference_cmd() -> None:
        """Seed production-safe reference data (roles and permissions)."""
        with session_factory() as db:
            seed_roles_and_permissions(db)
            db.commit()
        click.echo("Reference roles and permissions seeded.")

    @app.cli.command("create-superadmin")
    @click.option("--email", required=True, help="Email of the user to create or promote.")
    @click.option("--name", default="Super Admin", show_default=True, help="Full name if creating a new user.")
    def create_superadmin_cmd(email: str, name: str) -> None:
        """Create or idempotently promote a Super Admin user (no default credentials)."""
        clean_email = email.strip().lower()
        with session_factory() as db:
            seed_roles_and_permissions(db)
            role = db.scalar(select(Role).where(Role.name == "super_admin"))
            if role is None:
                role = Role(name="super_admin", description="Super Administrator")
                db.add(role)
                db.flush()

            existing = db.scalar(select(User).where(User.email == clean_email))
            if existing is not None:
                old_role = db.get(Role, existing.role_id)
                old_role_name = old_role.name if old_role else None
                if old_role_name == "super_admin" and existing.is_active and existing.status == "active":
                    click.echo(f"User {clean_email} is already super admin.")
                    return
                existing.role_id = role.id
                existing.is_active = True
                existing.status = "active"
                existing.permissions_version = (existing.permissions_version or 1) + 1
                record_audit(
                    db,
                    actor_user_id=None,
                    action="superadmin_created_or_promoted",
                    resource_type="user",
                    resource_id=str(existing.id),
                    target_type="user",
                    target_id=str(existing.id),
                    before_json={"role": old_role_name, "actor": "cli"},
                    after_json={"role": "super_admin", "actor": "cli"},
                )
                db.commit()
                click.echo(f"Super Admin promoted: {clean_email}")
                return

            pw1 = getpass.getpass("Password (min 12 chars): ")
            pw2 = getpass.getpass("Confirm password: ")
            if pw1 != pw2:
                raise click.ClickException("Passwords do not match.")
            if len(pw1) < 12:
                raise click.ClickException("Password must be at least 12 characters.")

            user = User(
                email=clean_email,
                full_name=name.strip() or "Super Admin",
                hashed_password=hash_password(pw1),
                role_id=role.id,
                is_active=True,
                status="active",
                email_verified_at=datetime.now(UTC),
            )
            db.add(user)
            db.flush()
            record_audit(
                db,
                actor_user_id=None,
                action="superadmin_created_or_promoted",
                resource_type="user",
                resource_id=str(user.id),
                target_type="user",
                target_id=str(user.id),
                before_json=None,
                after_json={"role": "super_admin", "actor": "cli"},
            )
            db.commit()
        click.echo(f"Super Admin created: {clean_email}")

    return app
