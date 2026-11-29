"""Flask route decorators enforcing deny-by-default authentication and RBAC."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import abort, g
from flask_login import current_user

from app.permissions.policy import has_permission


def require_permission(permission_key: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Require authenticated user holding `permission_key` (401 if anon, 403 if denied)."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not getattr(current_user, "is_authenticated", False):
                abort(401)
            db = getattr(g, "db", None)
            if db is None or not has_permission(db, current_user, permission_key):
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator
