"""Flask authentication, sessions, registration, and password-reset blueprint."""

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.core.security import COMMON_WEAK_PASSWORDS, hash_password, verify_password
from app.db.models.auth import (
    LoginAttempt,
    PasswordResetToken,
    Role,
    User,
    UserQuota,
    UserSession,
)
from app.permissions.policy import record_audit

auth_bp = Blueprint("auth", __name__)

LOCKOUT_MAX_ATTEMPTS = 5
LOCKOUT_WINDOW_MINUTES = 15


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


def _is_locked_out(email: str) -> bool:
    cutoff = datetime.now(UTC) - timedelta(minutes=LOCKOUT_WINDOW_MINUTES)
    recent_attempts = g.db.scalars(
        select(LoginAttempt)
        .where(LoginAttempt.email == email, LoginAttempt.attempted_at >= cutoff)
        .order_by(LoginAttempt.attempted_at.desc())
        .limit(LOCKOUT_MAX_ATTEMPTS)
    ).all()
    if len(recent_attempts) < LOCKOUT_MAX_ATTEMPTS:
        return False
    return all(not a.succeeded for a in recent_attempts)


@auth_bp.route("/login", methods=["GET", "POST"])
def login() -> str | WerkzeugResponse:
    if getattr(current_user, "is_authenticated", False):
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        next_url = request.form.get("next") or request.args.get("next")

        if _is_locked_out(email):
            flash("Account temporarily locked due to repeated failed attempts. Try again later.", "danger")
            return render_template("auth/login.html", next_url=next_url, email=email), 429  # type: ignore[return-value]

        user = g.db.scalar(select(User).where(User.email == email))
        valid, needs_rehash = (
            verify_password(password, user.hashed_password) if user is not None else (False, False)
        )

        g.db.add(
            LoginAttempt(
                email=email,
                ip_address=request.remote_addr,
                succeeded=bool(valid and user and user.is_active and user.status == "active"),
            )
        )

        if not valid or user is None or not user.is_active or user.status != "active":
            g.db.commit()
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", next_url=next_url, email=email), 401  # type: ignore[return-value]

        if needs_rehash:
            user.hashed_password = hash_password(password)

        bootstrap_email = os.environ.get("BOOTSTRAP_SUPERADMIN_EMAIL", "").strip().lower()
        if bootstrap_email and user.email.lower() == bootstrap_email:
            sa_role = g.db.scalar(select(Role).where(Role.name == "super_admin"))
            if sa_role is not None and user.role_id != sa_role.id:
                user.role_id = sa_role.id
                user.permissions_version = (user.permissions_version or 1) + 1

        user.last_login_at = datetime.now(UTC)
        raw_token = secrets.token_urlsafe(32)
        tok_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        g.db.add(
            UserSession(
                user_id=user.id,
                session_token_hash=tok_hash,
                ip_address=request.remote_addr,
                user_agent=(request.headers.get("User-Agent") or "")[:255],
                expires_at=datetime.now(UTC) + timedelta(hours=12),
            )
        )
        record_audit(
            g.db,
            actor_user_id=user.id,
            action="user_login",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=request.remote_addr,
            trace_id=getattr(g, "trace_id", None),
        )
        g.db.commit()

        login_user(user, remember=remember)
        session.permanent = True
        session["session_token"] = raw_token
        session["permissions_version"] = user.permissions_version
        flash("Signed in successfully.", "success")

        if _is_safe_next_url(next_url):
            assert next_url is not None
            return redirect(next_url)
        role_obj = g.db.get(Role, user.role_id)
        if role_obj and role_obj.name in {"super_admin", "co_admin", "admin"}:
            return redirect(url_for("admin_dashboard_view"))
        return redirect(url_for("user_dashboard_view"))

    return render_template(
        "auth/login.html",
        next_url=request.args.get("next"),
        email=request.args.get("email", ""),
    )


@auth_bp.post("/logout")
@login_required
def logout() -> WerkzeugResponse:
    raw_tok = session.get("session_token")
    if raw_tok:
        tok_hash = hashlib.sha256(str(raw_tok).encode("utf-8")).hexdigest()
        us = g.db.scalar(select(UserSession).where(UserSession.session_token_hash == tok_hash))
        if us:
            us.revoked_at = datetime.now(UTC)
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="user_logout",
        resource_type="user",
        resource_id=str(current_user.id),
        ip_address=request.remote_addr,
    )
    g.db.commit()
    logout_user()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register() -> str | WerkzeugResponse:
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")

        if len(email) < 5 or "@" not in email or len(full_name) < 2:
            flash("Please provide a valid email and full name.", "danger")
            return render_template("auth/register.html"), 400  # type: ignore[return-value]
        if len(password) < 8 or password.lower() in COMMON_WEAK_PASSWORDS:
            flash("Password must be at least 8 characters and not a common password.", "danger")
            return render_template("auth/register.html"), 400  # type: ignore[return-value]

        if g.db.scalar(select(User).where(User.email == email)) is not None:
            flash("An account with this email already exists.", "warning")
            return render_template("auth/register.html"), 409  # type: ignore[return-value]

        bootstrap_email = os.environ.get("BOOTSTRAP_SUPERADMIN_EMAIL", "").strip().lower()
        target_role_name = "super_admin" if (bootstrap_email and email == bootstrap_email) else "customer"
        role = g.db.scalar(select(Role).where(Role.name == target_role_name))
        if role is None:
            role = Role(name=target_role_name, description=target_role_name.replace("_", " ").title())
            g.db.add(role)
            g.db.flush()

        user = User(
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
            role_id=role.id,
            status="active",
            is_active=True,
            preferences={},
        )
        g.db.add(user)
        g.db.flush()
        g.db.add(UserQuota(user_id=user.id, daily_ai_limit=20, monthly_ai_limit=200))
        record_audit(
            g.db,
            actor_user_id=user.id,
            action="user_registered",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=request.remote_addr,
        )
        g.db.commit()
        flash("Registration complete. Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.route("/forgot", methods=["GET", "POST"])
def forgot_password() -> str | WerkzeugResponse:
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = g.db.scalar(select(User).where(User.email == email))
        if user is not None:
            raw_token = secrets.token_urlsafe(24)
            tok_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
            g.db.add(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=tok_hash,
                    purpose="reset",
                    expires_at=datetime.now(UTC) + timedelta(minutes=30),
                )
            )
            g.db.commit()
        flash("If that email exists, a password reset link has been queued.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")


@auth_bp.route("/reset/<token>", methods=["GET", "POST"])
def reset_password(token: str) -> str | WerkzeugResponse:
    tok_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    prt = g.db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == tok_hash))
    now = datetime.now(UTC)
    if prt is None or prt.used_at is not None:
        flash("Invalid or already-used reset token.", "danger")
        return redirect(url_for("auth.login"))
    exp = prt.expires_at if prt.expires_at.tzinfo else prt.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        flash("Reset token has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        new_pw = request.form.get("password", "")
        if len(new_pw) < 8 or new_pw.lower() in COMMON_WEAK_PASSWORDS:
            flash("Password must be at least 8 characters and not common.", "danger")
            return render_template("auth/reset.html", token=token), 400  # type: ignore[return-value]
        user = g.db.get(User, prt.user_id)
        if user:
            user.hashed_password = hash_password(new_pw)
            user.permissions_version += 1
        prt.used_at = now
        g.db.commit()
        flash("Password updated. Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset.html", token=token)


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile() -> str | WerkzeugResponse:
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        if len(full_name) >= 2:
            current_user.full_name = full_name
            g.db.commit()
            flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))

    quota = g.db.scalar(select(UserQuota).where(UserQuota.user_id == current_user.id))
    return render_template("auth/profile.html", quota=quota)


@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password() -> WerkzeugResponse:
    current_pw = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    ok, _ = verify_password(current_pw, current_user.hashed_password)
    if not ok:
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("auth.profile"))
    if len(new_pw) < 8 or new_pw.lower() in COMMON_WEAK_PASSWORDS:
        flash("New password must be at least 8 characters and not common.", "danger")
        return redirect(url_for("auth.profile"))
    current_user.hashed_password = hash_password(new_pw)
    current_user.permissions_version += 1
    g.db.commit()
    flash("Password changed. Please sign in again.", "success")
    logout_user()
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.route("/sessions", methods=["GET", "POST"])
@login_required
def active_sessions() -> str | WerkzeugResponse:
    if request.method == "POST":
        now = datetime.now(UTC)
        sessions = g.db.scalars(
            select(UserSession).where(
                UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None)
            )
        ).all()
        for us in sessions:
            us.revoked_at = now
        current_user.permissions_version += 1
        g.db.commit()
        logout_user()
        session.clear()
        flash("Logged out from all devices.", "info")
        return redirect(url_for("auth.login"))

    rows = g.db.scalars(
        select(UserSession)
        .where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.id.desc())
    ).all()
    active_count = g.db.scalar(
        select(func.count(UserSession.id)).where(
            UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None)
        )
    )
    return render_template("auth/sessions.html", sessions=rows, active_count=active_count or 0)
