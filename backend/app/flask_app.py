"""Flask application factory with Flask-Login, CSRF, Limiter, Talisman, and CLI."""

import getpass
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import click
from flask import Flask, Response, g, jsonify, render_template, request, session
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

    @app.get("/")
    def index() -> str:
        from sqlalchemy import select as _select

        from app.data_pipeline.normalizers import format_pkr
        from app.db.models.listings import Property as _Property

        featured_rows = list(
            g.db.scalars(
                _select(_Property)
                .where(_Property.is_canonical.is_(True), _Property.status.in_(("available", "active")))
                .order_by(_Property.last_updated.desc())
                .limit(6)
            ).all()
        )
        featured_properties = [
            {
                "id": p.id,
                "title": p.title,
                "purpose": p.purpose,
                "property_type": p.property_type,
                "price_formatted": format_pkr(p.price_pkr),
                "area_text": f"{p.original_area_value:g} {p.original_area_unit}",
                "location": p.raw_location_text,
                "bedrooms": p.bedrooms,
            }
            for p in featured_rows
        ]
        if getattr(current_user, "is_authenticated", False):
            role = g.db.get(Role, current_user.role_id)
            if role and role.name in {"super_admin", "co_admin", "sales_agent"}:
                return render_template("console/home.html")
            return render_template("portal/home.html", featured_properties=featured_properties)
        return render_template("auth/landing.html", featured_properties=featured_properties)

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
