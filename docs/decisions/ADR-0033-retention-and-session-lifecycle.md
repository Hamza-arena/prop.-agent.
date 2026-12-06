# ADR-0033: Data Retention, Session Lifecycle, and Two-Phase Deletion Draft

- **Status:** Draft (Phase 1) — pending privacy/data-owner sign-off.
- **Context:** `MASTER_SPEC.md` Section 15 and Section 19 (Phase 1 gate) require an explicit retention policy draft covering authentication sessions, login attempts, password reset tokens, audit logs, and user deletion workflows.

## Policy Defaults (Draft)

| Data Category | Active Retention | Purge / Revocation Mechanism |
|---|---|---|
| `user_sessions` (opaque session hashes) | 12 hours absolute (`SESSION_ABSOLUTE_HOURS`), immediate on logout/password reset/`permissions_version` bump | `revoked_at` timestamp; expired/revoked rows eligible for purge after 30 days |
| `password_reset_tokens` | 1 hour single-use (`used_at` set on consumption) | Expired/used tokens eligible for purge after 7 days |
| `login_attempts` | 90 days (15-minute sliding window for lockout throttling) | Partitioned/time-bounded cleanup after 90 days |
| `user_mfa_factors` | Lifetime of active MFA enrollment; `secret_ciphertext` encrypted with AES-256-GCM | Deleted on user deletion (`ON DELETE CASCADE`) or MFA disable |
| `audit_log` | 365 days minimum; PII masked via `redact_pii` before persistence | User ID nulled/anonymized on account deletion |
| `deletion_jobs` & `deletion_job_artifacts` | Two-phase status (`queued`/`completed` primary DB vs `backup_purge_status` from backup manifest) | Never report backup purge complete while `backup_purge_status` is `pending` or `unknown` |

## Consequences

- Authentication and session revocation work immediately without waiting for background purge jobs.
- Backup purge estimates and completion states remain separated from primary-database deletion state per Rule 39.
