"""Authentication (JWT + PBKDF2), user preferences, and hard data deletion."""

import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models.auth import AuditLog, ConsentRecord, Role, User
from app.db.models.documents import Document
from app.db.models.engagement import Alert, SavedProperty, SavedSearch
from app.db.session import get_db

router = APIRouter(prefix="/auth")


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: str
    password: str


class PreferencesUpdate(BaseModel):
    preferences: dict[str, Any]


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: int, role_name: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=12)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError(code="unauthorized", message="Missing bearer token", status_code=401)
    token = authorization.split(" ", 1)[1].strip()
    settings = get_settings()
    try:
        decoded = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        user_id = int(decoded["sub"])
    except Exception as exc:
        raise AppError(code="unauthorized", message="Invalid or expired token", status_code=401) from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(code="unauthorized", message="User not found or inactive", status_code=401)
    return user


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise AppError(code="email_exists", message="Email already registered", status_code=409)

    role = db.scalar(select(Role).where(Role.name == "user"))
    if role is None:
        role = Role(name="user", description="Standard buyer/investor user")
        db.add(role)
        db.flush()

    user = User(
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role_id=role.id,
        preferences={"default_vacancy_pct": 8.33, "default_tx_cost_pct": 8.0},
    )
    db.add(user)
    db.flush()
    db.add(
        AuditLog(
            user_id=user.id,
            action="user_registered",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()
    token = create_access_token(user.id, role.name)
    return {"user_id": user.id, "email": user.email, "access_token": token, "token_type": "bearer"}


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AppError(code="invalid_credentials", message="Invalid email or password", status_code=401)
    role = db.get(Role, user.role_id)
    token = create_access_token(user.id, role.name if role else "user")
    return {"user_id": user.id, "email": user.email, "access_token": token, "token_type": "bearer"}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "preferences": user.preferences,
    }


@router.put("/me/preferences")
def update_preferences(
    payload: PreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user.preferences = payload.preferences
    db.commit()
    return {"id": user.id, "preferences": user.preferences}


@router.delete("/me")
def delete_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Hard-delete user's saved properties, searches, alerts, documents, consent, and account."""
    db.execute(delete(Alert).where(Alert.user_id == user.id))
    db.execute(delete(SavedProperty).where(SavedProperty.user_id == user.id))
    db.execute(delete(SavedSearch).where(SavedSearch.user_id == user.id))
    db.execute(delete(Document).where(Document.user_id == user.id))
    db.execute(delete(ConsentRecord).where(ConsentRecord.user_id == user.id))
    db.execute(delete(AuditLog).where(AuditLog.user_id == user.id))
    db.delete(user)
    db.commit()
    return {"status": "deleted"}
