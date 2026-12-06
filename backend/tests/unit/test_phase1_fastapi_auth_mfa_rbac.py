"""Phase 1 tests: FastAPI /api/v1/auth/* & /api/v1/users/me OWASP auth, CSRF, MFA, and RBAC."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, SESSION_COOKIE_NAME, hash_token
from app.core.config import Settings
from app.core.totp import totp_at
from app.db.base import Base
from app.db.models.auth import PasswordResetToken, Role, User, UserSession
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions


def _make_test_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed_roles_and_permissions(db)
        if db.scalar(select(Role).where(Role.name == "system_service")) is None:
            db.add(Role(name="system_service", description="Internal service identity"))
        db.commit()

    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            field_encryption_key="test-field-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app), factory


def test_signup_login_csrf_refresh_logout_and_lockout() -> None:
    client, _ = _make_test_app()

    # Unauthenticated /me returns 401 Problem
    r_unauth = client.get("/api/v1/auth/me")
    assert r_unauth.status_code == 401
    assert r_unauth.headers["content-type"].startswith("application/problem+json")

    # Short password rejected (min_length=12)
    r_weak = client.post(
        "/api/v1/auth/signup",
        json={"email": "ali@example.com", "password": "short", "display_name": "Ali"},
    )
    assert r_weak.status_code == 422

    # Valid signup (with CNIC in display_name to verify PII redaction)
    r_up = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "ali@example.com",
            "password": "StrongPhase1Pass!99",
            "display_name": "Ali 35202-1234567-1",
        },
    )
    assert r_up.status_code == 201
    assert r_up.json()["status"] == "active"

    # Duplicate email -> 409
    r_dup = client.post(
        "/api/v1/auth/signup",
        json={"email": "ali@example.com", "password": "StrongPhase1Pass!99", "display_name": "Ali"},
    )
    assert r_dup.status_code == 409

    # Login succeeds and sets HttpOnly session cookie + CSRF cookie (no bearer/refresh token in body)
    r_in = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "StrongPhase1Pass!99"},
    )
    assert r_in.status_code == 200
    body = r_in.json()
    assert body["user"]["email"] == "ali@example.com"
    assert "[REDACTED_CNIC]" in body["user"]["display_name"]
    assert SESSION_COOKIE_NAME in client.cookies
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf

    # /auth/me works
    r_me = client.get("/api/v1/auth/me")
    assert r_me.status_code == 200
    assert r_me.json()["mfa_enabled"] is False

    # Refresh without CSRF header fails with 403
    assert client.post("/api/v1/auth/refresh").status_code == 403

    # Refresh with CSRF header rotates session & CSRF
    r_ref = client.post("/api/v1/auth/refresh", headers={CSRF_HEADER_NAME: csrf})
    assert r_ref.status_code == 200
    new_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert new_csrf

    # Logout revokes session
    r_out = client.post("/api/v1/auth/logout", headers={CSRF_HEADER_NAME: new_csrf})
    assert r_out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # 5 failed logins trigger 429 lockout
    for _ in range(5):
        r_bad = client.post(
            "/api/v1/auth/login",
            json={"email": "ali@example.com", "password": "WrongPassword!99"},
        )
        assert r_bad.status_code == 401
    r_locked = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "StrongPhase1Pass!99"},
    )
    assert r_locked.status_code == 429


def test_mfa_totp_enrollment_verify_profile_and_password_reset() -> None:
    client, factory = _make_test_app()
    client.post(
        "/api/v1/auth/signup",
        json={"email": "sara@example.com", "password": "SaraStrongPass!2026", "display_name": "Sara"},
    )
    r_in = client.post(
        "/api/v1/auth/login",
        json={"email": "sara@example.com", "password": "SaraStrongPass!2026"},
    )
    assert r_in.status_code == 200
    csrf = client.cookies.get(CSRF_COOKIE_NAME) or ""

    # Wrong password for 2FA enable -> 401
    r_bad_2fa = client.post(
        "/api/v1/auth/2fa/enable",
        json={"password": "WrongPassword!"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert r_bad_2fa.status_code == 401

    # Valid 2FA enable -> 201 with secret + otpauth_uri
    r_en = client.post(
        "/api/v1/auth/2fa/enable",
        json={"password": "SaraStrongPass!2026"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert r_en.status_code == 201
    secret = r_en.json()["secret"]
    assert r_en.json()["otpauth_uri"].startswith("otpauth://totp/")

    # Invalid TOTP -> 400
    assert (
        client.post(
            "/api/v1/auth/2fa/verify",
            json={"code": "000000", "purpose": "enrollment"},
            headers={CSRF_HEADER_NAME: csrf},
        ).status_code
        == 400
    )

    # Valid TOTP -> 200 + recovery codes
    code = totp_at(secret)
    r_ver = client.post(
        "/api/v1/auth/2fa/verify",
        json={"code": code, "purpose": "enrollment"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert r_ver.status_code == 200
    assert r_ver.json()["enabled"] is True
    assert len(r_ver.json()["recovery_codes"]) == 8
    assert client.get("/api/v1/auth/me").json()["mfa_enabled"] is True

    # Profile GET & PATCH
    r_prof = client.get("/api/v1/users/me")
    assert r_prof.status_code == 200
    r_patch = client.patch(
        "/api/v1/users/me",
        json={"display_name": "Sara Khan", "buyer_investor_mode": "investor"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["display_name"] == "Sara Khan"
    assert r_patch.json()["buyer_investor_mode"] == "investor"

    # Password reset start (unknown email still returns 202)
    assert (
        client.post("/api/v1/auth/password/reset", json={"email": "nobody@example.com"}).status_code
        == 202
    )
    assert (
        client.post("/api/v1/auth/password/reset", json={"email": "sara@example.com"}).status_code
        == 202
    )

    # Confirm reset revokes active session
    raw_reset = secrets.token_urlsafe(32)
    with factory() as db:
        u = db.scalar(select(User).where(User.email == "sara@example.com"))
        assert u is not None
        db.add(
            PasswordResetToken(
                user_id=u.id,
                token_hash=hash_token(raw_reset),
                purpose="reset",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()

    r_conf = client.post(
        "/api/v1/auth/password/reset/confirm",
        json={"token": raw_reset, "new_password": "SaraNewStrongPass!99"},
    )
    assert r_conf.status_code == 200
    # Old session is now revoked
    assert client.get("/api/v1/auth/me").status_code == 401


def test_system_service_role_cannot_access_human_auth_endpoints() -> None:
    client, factory = _make_test_app()
    raw_tok = secrets.token_urlsafe(32)
    with factory() as db:
        svc_role = db.scalar(select(Role).where(Role.name == "system_service"))
        assert svc_role is not None
        svc_user = User(
            email="svc@internal.propagent",
            full_name="System Service",
            hashed_password="!",
            role_id=svc_role.id,
            status="active",
            is_active=True,
            preferences={},
        )
        db.add(svc_user)
        db.flush()
        db.add(
            UserSession(
                user_id=svc_user.id,
                session_token_hash=hash_token(raw_tok),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()

    client.cookies.set(SESSION_COOKIE_NAME, raw_tok)
    r_denied = client.get("/api/v1/auth/me")
    assert r_denied.status_code == 403
    assert r_denied.headers["content-type"].startswith("application/problem+json")
