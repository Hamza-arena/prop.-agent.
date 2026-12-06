"""FastAPI v2.4.3 User Profile (/api/v1/users/me) router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v2.deps import (
    SessionPrincipal,
    get_db,
    require_csrf,
    require_v2_permission,
    user_public_uuid,
)
from app.contracts.requests import ProfilePatchRequest, UserPreferencesPatchRequest
from app.contracts.responses import UserPreferencesResponse, UserProfileResponse
from app.core.security import redact_pii
from app.db.models.canonical import UserPreference
from app.permissions.policy import record_audit

router = APIRouter(prefix="/api/v1/users", tags=["User Profile"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


def _build_profile(db: Session, principal: SessionPrincipal) -> UserProfileResponse:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    mode = "buyer"
    if pref and isinstance(pref.persona_preferences, dict):
        raw_mode = str(pref.persona_preferences.get("buyer_investor_mode", "buyer"))
        if raw_mode in {"buyer", "investor", "both"}:
            mode = raw_mode
    return UserProfileResponse(
        id=user_public_uuid(principal.user.id),
        email=principal.user.email,
        display_name=principal.user.full_name,
        preferred_city_id=None,
        buyer_investor_mode=mode,  # type: ignore[arg-type]
        status=principal.user.status,
    )


@router.get("/me", response_model=UserProfileResponse)
def get_user_profile(
    principal: SessionPrincipal = Depends(require_v2_permission("users:me:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return _build_profile(db, principal)


@router.patch("/me", response_model=UserProfileResponse)
def patch_user_profile(
    payload: ProfilePatchRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("users:me:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Update display name or buyer/investor mode for the authenticated user."""
    user = principal.user
    if payload.display_name is not None:
        user.full_name = redact_pii(payload.display_name.strip())

    if payload.buyer_investor_mode is not None:
        pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
        if pref is None:
            pref = UserPreference(
                user_id=user.id,
                persona_preferences={"buyer_investor_mode": payload.buyer_investor_mode},
            )
            db.add(pref)
        else:
            updated = dict(pref.persona_preferences or {})
            updated["buyer_investor_mode"] = payload.buyer_investor_mode
            pref.persona_preferences = updated

    record_audit(
        db,
        actor_user_id=user.id,
        action="api_user_profile_updated",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    db.refresh(user)
    return _build_profile(db, principal)


def _to_preferences_response(pref: UserPreference | None) -> UserPreferencesResponse:
    mode = "buyer"
    if pref and isinstance(pref.persona_preferences, dict):
        raw = str(pref.persona_preferences.get("buyer_investor_mode", "buyer"))
        if raw in {"buyer", "investor", "both"}:
            mode = raw
    unit = pref.area_unit if pref and pref.area_unit in {"marla", "kanal", "sq_ft", "sq_yd"} else "marla"
    return UserPreferencesResponse(
        preferred_city_id=None,
        currency="PKR",
        area_unit=unit,  # type: ignore[arg-type]
        language="en",
        buyer_investor_mode=mode,  # type: ignore[arg-type]
        memory_global_enabled=bool(pref.memory_global_enabled) if pref else False,
    )


@router.get("/preferences", response_model=UserPreferencesResponse)
def get_user_preferences(
    principal: SessionPrincipal = Depends(require_v2_permission("preferences:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> UserPreferencesResponse:
    """Return localization and global memory preferences for the authenticated user."""
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    return _to_preferences_response(pref)


@router.patch("/preferences", response_model=UserPreferencesResponse)
def patch_user_preferences(
    payload: UserPreferencesPatchRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("preferences:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> UserPreferencesResponse:
    """Update localization or global memory toggle for the authenticated user."""
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    if pref is None:
        pref = UserPreference(user_id=principal.user.id)
        db.add(pref)
    if payload.area_unit is not None:
        pref.area_unit = payload.area_unit
    if payload.memory_global_enabled is not None:
        pref.memory_global_enabled = payload.memory_global_enabled
    if payload.buyer_investor_mode is not None:
        updated = dict(pref.persona_preferences or {})
        updated["buyer_investor_mode"] = payload.buyer_investor_mode
        pref.persona_preferences = updated
    db.commit()
    db.refresh(pref)
    return _to_preferences_response(pref)
