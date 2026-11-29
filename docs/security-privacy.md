# Security, Privacy & Trust

1. **Authentication & Authorization:** PBKDF2-SHA256 password hashing (100,000 iterations), HS256 JWT access tokens, RBAC roles (`user`, `agent`, `admin`).
2. **Input & Upload Validation:** Pydantic v2 strict schemas on all endpoints; file-extension allow-list and 10 MB upload cap on CSV/JSON and document uploads.
3. **Consent & Retention:** Document upload requires `consent_granted=true` (`ConsentRecord` logged) and assigns a 90-day retention window.
4. **Encryption at Rest & Hard Delete:** Uploaded documents are encrypted at rest via `encrypt_bytes` (`backend/app/core/security.py`). `DELETE /api/v1/documents/{id}` and `DELETE /api/v1/auth/me` hard-delete files and DB rows.
5. **PII Redaction:** Pakistani CNICs (`XXXXX-XXXXXXX-X`) and mobile numbers are redacted in extracted fields, logs, and reports via `redact_pii`.
6. **Prompt-Injection Defense:** Untrusted listing descriptions and OCR text are sanitized via `sanitize_untrusted_text`, and the Orchestrator Verifier blocks forbidden legal/guarantee phrases.
