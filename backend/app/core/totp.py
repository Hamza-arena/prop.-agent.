"""RFC 6238 TOTP generation/verification and single-use recovery code helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret(num_bytes: int = 20) -> str:
    """Return a Base32-encoded TOTP secret without padding."""
    raw = secrets.token_bytes(num_bytes)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _decode_b32(secret: str) -> bytes:
    padded = secret.strip().upper()
    pad_len = (-len(padded)) % 8
    return base64.b32decode(padded + ("=" * pad_len))


def totp_at(secret: str, for_time: int | None = None, *, step: int = 30, digits: int = 6) -> str:
    """Compute the 6-digit RFC 6238 TOTP code for a given UNIX timestamp."""
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // step
    key = _decode_b32(secret)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return f"{code_int:0{digits}d}"


def verify_totp_code(
    secret: str,
    code: str,
    *,
    for_time: int | None = None,
    step: int = 30,
    window: int = 1,
) -> bool:
    """Verify a 6-digit TOTP code within +/- window time steps."""
    cleaned = code.strip()
    if not cleaned.isdigit() or len(cleaned) not in (6, 7, 8):
        return False
    ts = int(time.time()) if for_time is None else int(for_time)
    for offset in range(-window, window + 1):
        expected = totp_at(secret, for_time=ts + (offset * step), step=step, digits=6)
        if hmac.compare_digest(expected, cleaned):
            return True
    return False


def build_otpauth_uri(secret: str, *, account_email: str, issuer: str = "PropAgent AI") -> str:
    """Build standard otpauth:// URI for authenticator apps."""
    label = quote(f"{issuer}:{account_email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Generate plaintext recovery codes and their SHA-256 hashes."""
    codes: list[str] = []
    hashes: list[str] = []
    for _ in range(count):
        code = f"{secrets.randbelow(10_000_000):07d}"
        codes.append(code)
        hashes.append(hashlib.sha256(code.encode("utf-8")).hexdigest())
    return codes, hashes
