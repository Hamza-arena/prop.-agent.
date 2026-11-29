"""Admin blueprint for Users, Roles & Permissions matrix, Co-Admin grant/lock, Quotas, and Audit Log."""

from datetime import UTC, datetime

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.core.security import hash_password
from app.db.models.auth import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    User,
    UserPermissionOverride,
    UserQuota,
    UserSession,
)
from app.permissions.decorators import require_permission
from app.permissions.policy import (
    count_active_super_admins,
    get_effective_permissions,
    record_audit,
    set_user_permission_override,
)

admin_access_bp = Blueprint("admin_access", __name__, url_prefix="/admin")


@admin_access_bp.get("/users")
@require_permission("admin.users.view")
def list_users() -> str:
    q = request.args.get("q", "").strip().lower()
    stmt = select(User, Role).join(Role, User.role_id == Role.id).order_by(User.id.desc())
    rows = g.db.execute(stmt).all()
    if q:
        rows = [
            (u, r)
            for u, r in rows
            if q in u.email.lower() or q in u.full_name.lower() or q in r.name.lower()
        ]
    roles = g.db.scalars(select(Role).order_by(Role.id)).all()
    return render_template("admin/users.html", users=rows, roles=roles, query=q)


@admin_access_bp.post("/users/create")
@require_permission("admin.users.create")
def create_user() -> WerkzeugResponse:
    email = request.form.get("email", "").strip().lower()
    full_name = request.form.get("full_name", "").strip()
    password = request.form.get("password", "")
    role_id = int(request.form.get("role_id", "0"))

    if not email or len(password) < 8 or not role_id:
        flash("Valid email, password (>= 8 chars), and role are required.", "danger")
        return redirect(url_for("admin_access.list_users"))
    if g.db.scalar(select(User).where(User.email == email)) is not None:
        flash("Email already exists.", "warning")
        return redirect(url_for("admin_access.list_users"))

    user = User(
        email=email,
        full_name=full_name or email.split("@")[0],
        hashed_password=hash_password(password),
        role_id=role_id,
        status="active",
        is_active=True,
    )
    g.db.add(user)
    g.db.flush()
    g.db.add(UserQuota(user_id=user.id))
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_create_user",
        resource_type="user",
        resource_id=str(user.id),
        after_json={"email": email, "role_id": role_id},
        ip_address=request.remote_addr,
    )
    g.db.commit()
    flash(f"User {email} created.", "success")
    return redirect(url_for("admin_access.list_users"))


@admin_access_bp.post("/users/<int:user_id>/assign-role")
@require_permission("admin.users.assign_role")
def assign_role(user_id: int) -> WerkzeugResponse:
    target = g.db.get(User, user_id)
    if target is None:
        flash("User not found.", "danger")
        return redirect(url_for("admin_access.list_users"))

    if target.id == current_user.id:
        flash("You cannot demote or change your own role.", "danger")
        return redirect(url_for("admin_access.list_users"))

    current_role = g.db.get(Role, target.role_id)
    new_role_id = int(request.form.get("role_id", "0"))
    new_role = g.db.get(Role, new_role_id)
    if new_role is None:
        flash("Invalid role.", "danger")
        return redirect(url_for("admin_access.list_users"))

    if (
        current_role
        and current_role.name == "super_admin"
        and new_role.name != "super_admin"
        and count_active_super_admins(g.db) <= 1
    ):
        flash("Cannot demote the last active Super Admin.", "danger")
        return redirect(url_for("admin_access.list_users"))

    old_role_id = target.role_id
    target.role_id = new_role.id
    target.permissions_version += 1
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_assign_role",
        resource_type="user",
        resource_id=str(target.id),
        before_json={"role_id": old_role_id},
        after_json={"role_id": new_role.id, "role_name": new_role.name},
        ip_address=request.remote_addr,
    )
    g.db.commit()
    flash(f"Role updated to {new_role.name}.", "success")
    return redirect(url_for("admin_access.list_users"))


@admin_access_bp.post("/users/<int:user_id>/toggle-suspend")
@require_permission("admin.users.suspend")
def toggle_suspend(user_id: int) -> WerkzeugResponse:
    target = g.db.get(User, user_id)
    if target is None:
        flash("User not found.", "danger")
        return redirect(url_for("admin_access.list_users"))
    if target.id == current_user.id:
        flash("You cannot suspend yourself.", "danger")
        return redirect(url_for("admin_access.list_users"))

    role = g.db.get(Role, target.role_id)
    if (
        role
        and role.name == "super_admin"
        and target.status == "active"
        and count_active_super_admins(g.db) <= 1
    ):
        flash("Cannot suspend the last active Super Admin.", "danger")
        return redirect(url_for("admin_access.list_users"))

    before_status = target.status
    if target.status == "active":
        target.status = "suspended"
        target.is_active = False
        # Revoke active sessions immediately
        for us in g.db.scalars(
            select(UserSession).where(
                UserSession.user_id == target.id, UserSession.revoked_at.is_(None)
            )
        ).all():
            us.revoked_at = datetime.now(UTC)
    else:
        target.status = "active"
        target.is_active = True

    target.permissions_version += 1
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_toggle_suspend",
        resource_type="user",
        resource_id=str(target.id),
        before_json={"status": before_status},
        after_json={"status": target.status},
        ip_address=request.remote_addr,
    )
    g.db.commit()
    flash(f"User status set to {target.status}.", "info")
    return redirect(url_for("admin_access.list_users"))


@admin_access_bp.post("/users/<int:user_id>/delete")
@require_permission("admin.users.delete")
def soft_delete_user(user_id: int) -> WerkzeugResponse:
    target = g.db.get(User, user_id)
    if target is None:
        flash("User not found.", "danger")
        return redirect(url_for("admin_access.list_users"))
    if target.id == current_user.id:
        flash("You cannot delete yourself.", "danger")
        return redirect(url_for("admin_access.list_users"))

    role = g.db.get(Role, target.role_id)
    if role and role.name == "super_admin" and count_active_super_admins(g.db) <= 1:
        flash("Cannot delete the last active Super Admin.", "danger")
        return redirect(url_for("admin_access.list_users"))

    target.status = "deleted"
    target.is_active = False
    target.deleted_at = datetime.now(UTC)
    target.permissions_version += 1
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_soft_delete_user",
        resource_type="user",
        resource_id=str(target.id),
        ip_address=request.remote_addr,
    )
    g.db.commit()
    flash("User soft-deleted and sessions revoked.", "warning")
    return redirect(url_for("admin_access.list_users"))


@admin_access_bp.get("/roles")
@require_permission("admin.permissions.grant")
def roles_matrix() -> str:
    roles = g.db.scalars(select(Role).order_by(Role.id)).all()
    perms = g.db.scalars(select(Permission).order_by(Permission.category, Permission.key)).all()
    links = {
        (rp.role_id, rp.permission_id)
        for rp in g.db.scalars(select(RolePermission)).all()
    }
    return render_template("admin/roles.html", roles=roles, permissions=perms, links=links)


@admin_access_bp.route("/co-admin/<int:user_id>", methods=["GET", "POST"])
@require_permission("admin.permissions.grant")
def co_admin_access(user_id: int) -> str | WerkzeugResponse:
    target = g.db.get(User, user_id)
    if target is None:
        flash("User not found.", "danger")
        return redirect(url_for("admin_access.list_users"))

    if request.method == "POST":
        perm_key = request.form.get("permission_key", "")
        effect = request.form.get("effect", "grant")
        reason = request.form.get("reason", "").strip() or "Admin override"
        city_raw = request.form.get("city_id", "").strip()
        city_id = int(city_raw) if city_raw else None
        exp_raw = request.form.get("expires_at", "").strip()
        expires_at = datetime.fromisoformat(exp_raw).replace(tzinfo=UTC) if exp_raw else None

        try:
            set_user_permission_override(
                g.db,
                actor=current_user,
                target_user=target,
                permission_key=perm_key,
                effect=effect,
                reason=reason,
                city_id=city_id,
                expires_at=expires_at,
                ip_address=request.remote_addr,
            )
            g.db.commit()
            flash(f"Applied {effect} on {perm_key} for {target.email}.", "success")
        except (PermissionError, ValueError) as exc:
            g.db.rollback()
            flash(str(exc), "danger")
        return redirect(url_for("admin_access.co_admin_access", user_id=user_id))

    perms = g.db.scalars(select(Permission).order_by(Permission.category, Permission.key)).all()
    effective = get_effective_permissions(g.db, target)
    overrides = g.db.scalars(
        select(UserPermissionOverride)
        .where(UserPermissionOverride.user_id == target.id)
        .order_by(UserPermissionOverride.id.desc())
    ).all()
    return render_template(
        "admin/co_admin.html",
        target=target,
        permissions=perms,
        effective=effective,
        overrides=overrides,
    )


@admin_access_bp.get("/audit")
@require_permission("admin.audit.view")
def audit_viewer() -> str:
    logs = g.db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(100)).all()
    return render_template("admin/audit.html", logs=logs)
