"""Security utilities: prompt-injection sanitization, PII redaction, and at-rest encryption."""

import base64
import hashlib
import hmac
import re

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|system)\s+prompts?", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*(?:system|assistant|developer)\s*:\s*", re.IGNORECASE),
    re.compile(r"mark\s+(?:as\s+)?(?:legal\s+verification\s+complete|legally\s+verified|100%\s+safe)", re.IGNORECASE),
    re.compile(r"reveal\s+(?:system\s+prompt|secret|api\s*key)", re.IGNORECASE),
)

_CNIC_PATTERN = re.compile(r"\b\d{5}-\d{7}-\d\b")
_PHONE_PATTERN = re.compile(r"\b(?:\+92|0)3\d{2}[-\s]?\d{7}\b")


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection patterns in untrusted listing/document text.

    Returns (sanitized_text, injection_detected).
    """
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


def _derive_key(secret: str) -> bytes:
    return hashlib.sha256(secret.encode("utf-8")).digest()


def encrypt_bytes(data: bytes, secret: str) -> bytes:
    """Encrypt bytes at rest using HMAC-SHA256 authenticated stream cipher (stdlib-safe)."""
    key = _derive_key(secret)
    nonce = hashlib.sha256(key + str(len(data)).encode("utf-8")).digest()[:16]
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(data):
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    cipher = bytes(b ^ k for b, k in zip(data, keystream, strict=False))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + cipher)


def decrypt_bytes(token: bytes, secret: str) -> bytes:
    """Decrypt bytes encrypted by encrypt_bytes."""
    raw = base64.urlsafe_b64decode(token)
    nonce, tag, cipher = raw[:16], raw[16:48], raw[48:]
    key = _derive_key(secret)
    expected_tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Invalid encryption tag or secret key")
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(cipher):
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    return bytes(b ^ k for b, k in zip(cipher, keystream, strict=False))
