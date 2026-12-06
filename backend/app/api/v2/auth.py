"""FastAPI v2.4.3 Authentication, Session Cookie, Password Reset, and MFA TOTP router."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.v2.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SessionPrincipal,
    canonical_role_name,
    get_db,
    hash_token,
    require_csrf,
    require_v2_permission,
    user_public_uuid,
)
from app.contracts.requests import (
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetStartRequest,
    SignupRequest,
    TwoFactorEnableRequest,
    TwoFactorVerifyRequest,
)
from app.contracts.responses import (
    AuthenticatedPrincipalResponse,
    AuthSessionResponse,
    MfaEnrollmentResponse,
    MfaStatusResponse,
    OperationStatusResponse,
    PublicUserResponse,
    SignupResponse,
)
from app.core.security import (
    COMMON_WEAK_PASSWORDS,
    decrypt_bytes,
    encrypt_bytes,
    hash_password,
    redact_pii,
    verify_password,
)
from app.core.totp import (
    build_otpauth_uri,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp_code,
)
from app.db.models.auth import (
    LoginAttempt,
    PasswordResetToken,
    Role,
    User,
    UserMfaFactor,
    UserQuota,
    UserSession,
)
from app.db.models.canonical import UserPreference
from app.permissions.policy import record_audit

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


def _to_public_user(user: User, role_name: str) -> PublicUserResponse:
    return PublicUserResponse(
        id=user_public_uuid(user.id),
        email=user.email,
        display_name=user.full_name,
        role=canonical_role_name(role_name),
        status=user.status,
    )


def _issue_session_cookies(
    request: Request,
    response: Response,
    *,
    raw_session_token: str,
    csrf_token: str,
    max_age_seconds: int,
) -> None:
    is_prod = request.app.state.settings.app_env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        max_age=max_age_seconds,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age_seconds,
        httponly=False,
        secure=is_prod,
        samesite="lax",
        path="/",
    )


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> SignupResponse:
    """Register a new user account with Argon2id password hashing."""
    email = payload.email.strip().lower()
    if payload.password.lower() in COMMON_WEAK_PASSWORDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is too common; choose a stronger passphrase.",
        )
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = db.scalar(select(Role).where(Role.name == "customer"))
    if role is None:
        role = Role(name="customer", description="Customer")
        db.add(role)
        db.flush()

    user = User(
        email=email,
        full_name=redact_pii(payload.display_name.strip()),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        status="active",
        is_active=True,
        preferences={},
    )
    db.add(user)
    db.flush()
    db.add(UserQuota(user_id=user.id, daily_ai_limit=20, monthly_ai_limit=200))
    db.add(UserPreference(user_id=user.id))
    record_audit(
        db,
        actor_user_id=user.id,
        action="api_user_signup",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return SignupResponse(
        user_id=user_public_uuid(user.id),
        status="active",
        verification_required=False,
        trace_id=request.state.trace_id,
    )


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Authenticate credentials, enforce lockout throttling, and issue opaque session cookie."""
    email = payload.email.strip().lower()
    now = datetime.now(UTC)
    window_start = now - timedelta(minutes=15)
    client_ip = request.client.host if request.client else None

    recent_failures = int(
        db.scalar(
            select(func.count(LoginAttempt.id)).where(
                LoginAttempt.email == email,
                LoginAttempt.succeeded.is_(False),
                LoginAttempt.attempted_at >= window_start,
            )
        )
        or 0
    )
    if recent_failures >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again in 15 minutes.",
        )

    user = db.scalar(select(User).where(User.email == email))
    valid = False
    needs_rehash = False
    if user is not None and user.is_active and user.status == "active" and user.deleted_at is None:
        valid, needs_rehash = verify_password(payload.password, user.hashed_password)

    db.add(LoginAttempt(email=email, ip_address=client_ip, succeeded=valid, attempted_at=now))
    if not valid or user is None:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if needs_rehash:
        user.hashed_password = hash_password(payload.password)
    user.last_login_at = now

    session_hours = request.app.state.settings.session_absolute_hours
    expires_at = now + timedelta(hours=session_hours)
    raw_session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)

    db.add(
        UserSession(
            user_id=user.id,
            session_token_hash=hash_token(raw_session_token),
            ip_address=client_ip,
            user_agent=(request.headers.get("user-agent") or "")[:255],
            last_seen_at=now,
            expires_at=expires_at,
        )
    )
    role = db.get(Role, user.role_id)
    role_name = role.name if role else "customer"
    record_audit(
        db,
        actor_user_id=user.id,
        action="api_user_login",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        trace_id=request.state.trace_id,
    )
    db.commit()

    _issue_session_cookies(
        request,
        response,
        raw_session_token=raw_session_token,
        csrf_token=csrf_token,
        max_age_seconds=session_hours * 3600,
    )
    return AuthSessionResponse(
        user=_to_public_user(user, role_name),
        session_expires_at=expires_at,
        permissions_version=user.permissions_version,
        trace_id=request.state.trace_id,
    )


@router.post("/refresh", response_model=AuthSessionResponse)
def refresh_session(
    request: Request,
    response: Response,
    principal: SessionPrincipal = Depends(require_v2_permission("auth:session", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Rotate opaque session token and extend session expiry."""
    now = datetime.now(UTC)
    session_hours = request.app.state.settings.session_absolute_hours
    new_expires_at = now + timedelta(hours=session_hours)
    new_raw_token = secrets.token_urlsafe(32)
    new_csrf = secrets.token_urlsafe(24)

    sess = db.get(UserSession, principal.session.id)
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked.")
    sess.session_token_hash = hash_token(new_raw_token)
    sess.expires_at = new_expires_at
    sess.last_seen_at = now
    db.commit()

    _issue_session_cookies(
        request,
        response,
        raw_session_token=new_raw_token,
        csrf_token=new_csrf,
        max_age_seconds=session_hours * 3600,
    )
    return AuthSessionResponse(
        user=_to_public_user(principal.user, principal.raw_role_name),
        session_expires_at=new_expires_at,
        permissions_version=principal.user.permissions_version,
        trace_id=request.state.trace_id,
    )


@router.post("/logout", response_model=OperationStatusResponse)
def logout(
    request: Request,
    response: Response,
    principal: SessionPrincipal = Depends(require_v2_permission("auth:session", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Revoke the current server-side session and clear auth cookies."""
    now = datetime.now(UTC)
    sess = db.get(UserSession, principal.session.id)
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at = now
    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_user_logout",
        resource_type="user",
        resource_id=str(principal.user.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return OperationStatusResponse(
        status="completed",
        message="Signed out.",
        trace_id=request.state.trace_id,
    )


@router.get("/me", response_model=AuthenticatedPrincipalResponse)
def get_me(
    principal: SessionPrincipal = Depends(require_v2_permission("auth:session", _ALL_HUMAN_ROLES)),
) -> AuthenticatedPrincipalResponse:
    """Return authenticated principal, canonical role, permissions_version, and MFA status."""
    return AuthenticatedPrincipalResponse(
        user=_to_public_user(principal.user, principal.raw_role_name),
        permissions_version=principal.user.permissions_version,
        mfa_enabled=principal.mfa_enabled,
    )


@router.post("/password/reset", response_model=OperationStatusResponse, status_code=status.HTTP_202_ACCEPTED)
def password_reset_start(
    payload: PasswordResetStartRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Issue a single-use password reset token without revealing account existence."""
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active and user.deleted_at is None:
        raw_tok = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_tok),
                purpose="reset",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        record_audit(
            db,
            actor_user_id=user.id,
            action="api_password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=request.client.host if request.client else None,
            trace_id=request.state.trace_id,
        )
        db.commit()
    return OperationStatusResponse(
        status="accepted",
        message="If an account exists for this email, password reset instructions have been queued.",
        trace_id=request.state.trace_id,
    )


@router.post("/password/reset/confirm", response_model=OperationStatusResponse)
def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Confirm single-use reset token, update Argon2id hash, and revoke all active sessions."""
    if payload.new_password.lower() in COMMON_WEAK_PASSWORDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password is too common.",
        )

    tok = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(payload.token),
            PasswordResetToken.purpose == "reset",
        )
    )
    now = datetime.now(UTC)
    if tok is None or tok.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used token.")
    exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=UTC)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired.")

    user = db.get(User, tok.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account unavailable.")

    user.hashed_password = hash_password(payload.new_password)
    user.permissions_version = (user.permissions_version or 1) + 1
    tok.used_at = now
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit(
        db,
        actor_user_id=user.id,
        action="api_password_reset_confirmed",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return OperationStatusResponse(
        status="completed",
        message="Password updated and active sessions revoked.",
        trace_id=request.state.trace_id,
    )


@router.post("/2fa/enable", response_model=MfaEnrollmentResponse, status_code=status.HTTP_201_CREATED)
def enable_2fa(
    payload: TwoFactorEnableRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("auth:session", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MfaEnrollmentResponse:
    """Begin TOTP MFA enrollment after verifying the user's current password."""
    valid, _needs_rehash = verify_password(payload.password, principal.user.hashed_password)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    secret = generate_totp_secret()
    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    ciphertext = encrypt_bytes(secret.encode("utf-8"), enc_key, purpose="mfa_totp")
    now = datetime.now(UTC)

    factor = db.scalar(select(UserMfaFactor).where(UserMfaFactor.user_id == principal.user.id))
    if factor is None:
        factor = UserMfaFactor(
            user_id=principal.user.id,
            secret_ciphertext=ciphertext,
            is_enabled=False,
            recovery_code_hashes=[],
            enrolled_at=now,
        )
        db.add(factor)
    else:
        factor.secret_ciphertext = ciphertext
        factor.is_enabled = False
        factor.verified_at = None
        factor.enrolled_at = now
    db.flush()

    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_mfa_enrollment_started",
        resource_type="user_mfa_factor",
        resource_id=str(factor.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()

    return MfaEnrollmentResponse(
        enrollment_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:mfa:{factor.id}"),
        secret=secret,
        otpauth_uri=build_otpauth_uri(secret, account_email=principal.user.email),
        expires_at=now + timedelta(minutes=15),
    )


@router.post("/2fa/verify", response_model=MfaStatusResponse)
def verify_2fa(
    payload: TwoFactorVerifyRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("auth:session", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MfaStatusResponse:
    """Verify a 6-digit TOTP code (or recovery code) to complete enrollment or verify MFA."""
    factor = db.scalar(select(UserMfaFactor).where(UserMfaFactor.user_id == principal.user.id))
    if factor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No MFA enrollment found.",
        )

    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    secret = decrypt_bytes(factor.secret_ciphertext, enc_key, purpose="mfa_totp").decode("utf-8")

    code_ok = verify_totp_code(secret, payload.code)
    used_recovery: bool = False
    if not code_ok and factor.is_enabled:
        code_hash = hashlib.sha256(payload.code.strip().encode("utf-8")).hexdigest()
        remaining = [h for h in factor.recovery_code_hashes if not hmac.compare_digest(h, code_hash)]
        if len(remaining) < len(factor.recovery_code_hashes):
            code_ok = True
            used_recovery = True
            factor.recovery_code_hashes = remaining

    if not code_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid MFA verification code.",
        )

    recovery_codes: list[str] = []
    if payload.purpose == "enrollment" or not factor.is_enabled:
        factor.is_enabled = True
        factor.verified_at = datetime.now(UTC)
        recovery_codes, hashes = generate_recovery_codes()
        factor.recovery_code_hashes = hashes

    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_mfa_verified",
        resource_type="user_mfa_factor",
        resource_id=str(factor.id),
        after_json={"purpose": payload.purpose, "used_recovery": used_recovery},
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return MfaStatusResponse(enabled=factor.is_enabled, recovery_codes=recovery_codes)
