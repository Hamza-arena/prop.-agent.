"""FastAPI dependencies for DB sessions, opaque session-cookie auth, CSRF, and method-level RBAC."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from collections.abc import Callable, Generator
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.auth import Role, User, UserMfaFactor, UserSession

SESSION_COOKIE_NAME = "propagent_session"
CSRF_COOKIE_NAME = "propagent_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_LEGACY_TO_CANONICAL_ROLE: dict[str, str] = {
    "customer": "user",
    "sales_agent": "user",
    "co_admin": "admin",
    "super_admin": "admin",
    "user": "user",
    "data_curator": "data_curator",
    "model_operator": "model_operator",
    "admin": "admin",
    "system_service": "system_service",
}

# Method-level canonical permission defaults aligned with docs/openapi.yaml & MASTER_SPEC §15.2
CANONICAL_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "user": frozenset(
        {
            "auth:session",
            "users:me:read",
            "users:me:write",
            "properties:read",
            "saved_searches:read",
            "saved_searches:write",
            "watchlists:read",
            "watchlists:write",
            "notifications:read",
            "notifications:write",
            "chat:read",
            "chat:write",
            "preferences:read",
            "preferences:write",
            "valuations:read",
            "investment:read",
            "investment:write",
            "recommendations:read",
            "documents:read",
            "documents:write",
            "reports:read",
            "reports:write",
            "risk:read",
        }
    ),
    "data_curator": frozenset(
        {
            "auth:session",
            "users:me:read",
            "users:me:write",
            "properties:read",
            "data_source:read",
            "ingestion:read",
            "documents:review_limited",
            "risk:review",
        }
    ),
    "model_operator": frozenset(
        {
            "auth:session",
            "users:me:read",
            "users:me:write",
            "data_source:read",
            "ingestion:read",
            "ingestion:write",
            "models:read",
            "models:operate",
            "ingestion:run",
            "eval:read",
        }
    ),
    "admin": frozenset({"*"}),
    "system_service": frozenset(
        {
            "system:purge",
            "system:ingestion",
            "system:metrics",
        }
    ),
}


@dataclass(frozen=True)
class SessionPrincipal:
    """Authenticated principal resolved from an opaque server-side session cookie."""

    user: User
    session: UserSession
    raw_role_name: str
    canonical_role: str
    mfa_enabled: bool


def user_public_uuid(user_id: int) -> uuid.UUID:
    """Return deterministic UUIDv5 public identifier for an integer user ID."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:user:{user_id}")


def canonical_role_name(role_name: str) -> str:
    """Map legacy or canonical role name into the v2.4.3 canonical role set."""
    return _LEGACY_TO_CANONICAL_ROLE.get(role_name.strip().lower(), "user")


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield an isolated SQLAlchemy session bound to the app's engine."""
    factory = sessionmaker(
        bind=request.app.state.engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    db = factory()
    try:
        yield db
    finally:
        db.close()


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque session or reset token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def require_csrf(request: Request) -> None:
    """Verify double-submit CSRF header matches CSRF cookie for state-changing browser calls."""
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
    csrf_header = request.headers.get(CSRF_HEADER_NAME, "")
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token.",
        )


def get_current_principal(
    request: Request,
    db: Session = Depends(get_db),
) -> SessionPrincipal:
    """Validate opaque session cookie against user_sessions and user status."""
    raw_session = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not raw_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    tok_hash = hash_token(raw_session)
    sess = db.scalar(select(UserSession).where(UserSession.session_token_hash == tok_hash))
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or revoked.",
        )

    now = datetime.now(UTC)
    exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired.",
        )

    user = db.get(User, sess.user_id)
    if user is None or not user.is_active or user.status != "active" or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive.",
        )

    role = db.get(Role, user.role_id)
    raw_role = role.name if role else "customer"
    canon_role = canonical_role_name(raw_role)

    mfa = db.scalar(select(UserMfaFactor).where(UserMfaFactor.user_id == user.id))
    mfa_enabled = bool(mfa and mfa.is_enabled)

    sess.last_seen_at = now
    db.commit()

    return SessionPrincipal(
        user=user,
        session=sess,
        raw_role_name=raw_role,
        canonical_role=canon_role,
        mfa_enabled=mfa_enabled,
    )


def require_v2_permission(
    permission_key: str,
    allowed_roles: tuple[str, ...],
) -> Callable[..., SessionPrincipal]:
    """Enforce method-level RBAC permission and allowed canonical roles server-side."""

    def _dependency(
        principal: SessionPrincipal = Depends(get_current_principal),
    ) -> SessionPrincipal:
        if principal.canonical_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.canonical_role}' is not authorized for {permission_key}.",
            )
        role_perms = CANONICAL_ROLE_PERMISSIONS.get(principal.canonical_role, frozenset())
        if "*" not in role_perms and permission_key not in role_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission_key}' denied.",
            )
        return principal

    return _dependency
