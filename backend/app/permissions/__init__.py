"""RBAC permission registry, policy evaluation, and route decorators."""

from app.permissions.decorators import require_permission
from app.permissions.policy import (
    get_effective_permissions,
    has_permission,
    record_audit,
    set_user_permission_override,
)
from app.permissions.registry import (
    PERMISSION_DEFINITIONS,
    ROLE_DEFAULTS,
    seed_roles_and_permissions,
)

__all__ = [
    "PERMISSION_DEFINITIONS",
    "ROLE_DEFAULTS",
    "get_effective_permissions",
    "has_permission",
    "record_audit",
    "require_permission",
    "seed_roles_and_permissions",
    "set_user_permission_override",
]
