"""Permission evaluation, Co-Admin grant/lock overrides, and audit logging."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.auth import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    User,
    UserPermissionOverride,
)


def record_audit(
    db: Session,
    *,
    actor_user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
    ip_address: str | None = None,
    trace_id: str | None = None,
) -> None:
    """Append an immutable entry to audit_log."""
    db.add(
        AuditLog(
            user_id=actor_user_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            target_type=target_type or resource_type,
            target_id=target_id or resource_id,
            before_json=before_json,
            after_json=after_json,
            ip_address=ip_address,
            trace_id=trace_id,
        )
    )


def get_effective_permissions(
    db: Session,
    user: User,
    *,
    city_id: int | None = None,
    now: datetime | None = None,
) -> set[str]:
    """Compute effective permissions: role_permissions + active grants - active locks."""
    if not user.is_active or user.status != "active":
        return set()

    ref_time = now or datetime.now(UTC)

    role_keys = set(
        db.scalars(
            select(Permission.key)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == user.role_id)
        ).all()
    )

    overrides = db.execute(
        select(UserPermissionOverride, Permission.key)
        .join(Permission, UserPermissionOverride.permission_id == Permission.id)
        .where(UserPermissionOverride.user_id == user.id)
    ).all()

    grants: set[str] = set()
    locks: set[str] = set()
    for ov, perm_key in overrides:
        if ov.expires_at is not None:
            exp = ov.expires_at if ov.expires_at.tzinfo else ov.expires_at.replace(tzinfo=UTC)
            if exp <= ref_time:
                continue
        if ov.city_id is not None and city_id is not None and ov.city_id != city_id:
            continue
        if ov.effect == "grant":
            grants.add(perm_key)
        elif ov.effect == "lock":
            locks.add(perm_key)

    return (role_keys | grants) - locks


def has_permission(
    db: Session,
    user: User | None,
    permission_key: str,
    *,
    city_id: int | None = None,
) -> bool:
    """Return True if user holds permission_key."""
    if user is None:
        return False
    return permission_key in get_effective_permissions(db, user, city_id=city_id)


def set_user_permission_override(
    db: Session,
    *,
    actor: User,
    target_user: User,
    permission_key: str,
    effect: str,
    reason: str,
    city_id: int | None = None,
    expires_at: datetime | None = None,
    ip_address: str | None = None,
) -> UserPermissionOverride:
    """Grant or lock a permission for a user, enforcing granter rules and immediate invalidation."""
    if effect not in {"grant", "lock"}:
        raise ValueError("Effect must be 'grant' or 'lock'")

    actor_perms = get_effective_permissions(db, actor)
    if "admin.permissions.grant" not in actor_perms:
        raise PermissionError("Actor lacks admin.permissions.grant permission")
    if effect == "grant" and permission_key not in actor_perms:
        raise PermissionError(f"Cannot grant '{permission_key}' because actor does not hold it")

    perm = db.scalar(select(Permission).where(Permission.key == permission_key))
    if perm is None:
        raise ValueError(f"Unknown permission key: {permission_key}")

    existing = db.scalar(
        select(UserPermissionOverride).where(
            UserPermissionOverride.user_id == target_user.id,
            UserPermissionOverride.permission_id == perm.id,
            UserPermissionOverride.city_id == city_id,
        )
    )
    before = {"effect": existing.effect, "reason": existing.reason} if existing else None

    if existing:
        existing.effect = effect
        existing.reason = reason
        existing.expires_at = expires_at
        existing.granted_by_user_id = actor.id
        ov = existing
    else:
        ov = UserPermissionOverride(
            user_id=target_user.id,
            permission_id=perm.id,
            effect=effect,
            city_id=city_id,
            expires_at=expires_at,
            granted_by_user_id=actor.id,
            reason=reason,
        )
        db.add(ov)

    # Immediate session/permission invalidation
    target_user.permissions_version += 1

    record_audit(
        db,
        actor_user_id=actor.id,
        action=f"permission_{effect}",
        resource_type="user_permission_override",
        resource_id=f"{target_user.id}:{permission_key}",
        target_type="user",
        target_id=str(target_user.id),
        before_json=before,
        after_json={"effect": effect, "permission": permission_key, "reason": reason},
        ip_address=ip_address,
    )
    db.flush()
    return ov


def count_active_super_admins(db: Session) -> int:
    """Return number of active super_admin users."""
    super_role = db.scalar(select(Role).where(Role.name == "super_admin"))
    if super_role is None:
        return 0
    cnt = db.scalar(
        select(func.count(User.id)).where(
            User.role_id == super_role.id,
            User.is_active.is_(True),
            User.status == "active",
        )
    )
    return int(cnt or 0)
