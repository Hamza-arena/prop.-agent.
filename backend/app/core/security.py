"""Security utilities: argon2id hashing, AES-GCM encryption, prompt-injection defense, PII redaction."""

import base64
import hashlib
import hmac
import os
import re

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PH = PasswordHasher()

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|system)\s+prompts?", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*(?:system|assistant|developer)\s*:\s*", re.IGNORECASE),
    re.compile(
        r"mark\s+(?:as\s+)?(?:legal\s+verification\s+complete|legally\s+verified|100%\s+safe)",
        re.IGNORECASE,
    ),
    re.compile(r"reveal\s+(?:system\s+prompt|secret|api\s*key)", re.IGNORECASE),
)

_CNIC_PATTERN = re.compile(r"\b\d{5}-\d{7}-\d\b")
_PHONE_PATTERN = re.compile(r"\b(?:\+92|0)3\d{2}[-\s]?\d{7}\b")

COMMON_WEAK_PASSWORDS: frozenset[str] = frozenset(
    {
        "password",
        "password123",
        "12345678",
        "123456789",
        "qwerty123",
        "admin123",
        "letmein",
        "welcome123",
        "pakistan123",
    }
)


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection patterns in untrusted listing/document text."""
    detected = False
    cleaned = text
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            detected = True
            cleaned = pat.sub("[UNTRUSTED_INSTRUCTION_STRIPPED]", cleaned)
    return cleaned, detected


def redact_pii(text: str) -> str:
    """Redact Pakistani CNICs and mobile numbers for logs and reports."""
    out = _CNIC_PATTERN.sub("[REDACTED_CNIC]", text)
    out = _PHONE_PATTERN.sub("[REDACTED_PHONE]", out)
    return out


def hash_password(password: str) -> str:
    """Hash password with argon2id."""
    return _PH.hash(password)


def verify_password(password: str, stored: str) -> tuple[bool, bool]:
    """Verify password against argon2id or legacy PBKDF2-SHA256 hash.

    Returns (is_valid, needs_rehash).
    """
    if stored.startswith("$argon2"):
        try:
            ok = _PH.verify(stored, password)
            return ok, _PH.check_needs_rehash(stored)
        except VerifyMismatchError:
            return False, False
        except Exception:
            return False, False

    # Legacy PBKDF2-SHA256 format ("<salt_hex>:<dk_hex>") -> rehash to argon2id on login
    try:
        salt_hex, dk_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
        if hmac.compare_digest(actual, expected):
            return True, True
        return False, False
    except Exception:
        return False, False


def derive_domain_key(secret: str, purpose: str) -> bytes:
    """Derive a 32-byte purpose-separated key using HMAC-SHA256."""
    return hmac.new(secret.encode("utf-8"), purpose.encode("utf-8"), hashlib.sha256).digest()


def encrypt_bytes(data: bytes, key_material: str, *, purpose: str = "document") -> bytes:
    """Encrypt bytes using AES-256-GCM with a random 12-byte nonce."""
    key = derive_domain_key(key_material, purpose)
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, data, None)
    return base64.urlsafe_b64encode(nonce + ciphertext)


def decrypt_bytes(token: bytes, key_material: str, *, purpose: str = "document") -> bytes:
    """Decrypt AES-256-GCM bytes produced by encrypt_bytes."""
    raw = base64.urlsafe_b64decode(token)
    if len(raw) < 28:
        raise ValueError("Invalid ciphertext length")
    nonce, ciphertext = raw[:12], raw[12:]
    key = derive_domain_key(key_material, purpose)
    return AESGCM(key).decrypt(nonce, ciphertext, None)


def encrypt_text(plaintext: str, key_material: str, *, purpose: str = "field") -> str:
    """Encrypt a UTF-8 string (e.g. CNIC, DOB, address) with AES-256-GCM."""
    return encrypt_bytes(plaintext.encode("utf-8"), key_material, purpose=purpose).decode("ascii")


def decrypt_text(token: str, key_material: str, *, purpose: str = "field") -> str:
    """Decrypt a UTF-8 string encrypted with encrypt_text."""
    return decrypt_bytes(token.encode("ascii"), key_material, purpose=purpose).decode("utf-8")


def mask_cnic(cnic: str) -> str:
    """Mask CNIC for display (e.g. 35202-*******-1)."""
    cleaned = cnic.strip()
    if len(cleaned) >= 6:
        return f"{cleaned[:5]}-*******-{cleaned[-1]}"
    return "***"
