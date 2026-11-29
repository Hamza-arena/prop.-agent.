# Operations Runbook — PropAgent AI

## Health & Readiness
- **Liveness:** `GET /health` -> `200 {"status": "ok"}`
- **Readiness (DB check):** `GET /ready` -> `200 {"status": "ready"}` (or `503` if DB unreachable)

## Scheduled Jobs
- `propagent.expire_stale_offers`: expires open offers past `expires_at` and updates waiting list.
- `propagent.mark_overdue_installments`: marks pending/partial installments past `due_date` as `overdue`.

## Incident Response
- **Model artifact SHA-256 mismatch:** `load_or_train_bundle` refuses to unpickle tampered `.pkl` files. Re-train and promote a clean model or set `ML_LITE_MODE=true`.
- **Co-Admin permission leak:** Revoke/lock via `/admin/users` or `/admin/roles`; incrementing `permissions_version` invalidates active sessions immediately.
- **Account lockout:** Triggered after repeated failed login attempts (`login_attempts`). Unlock via `/admin/users`.
