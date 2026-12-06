# Launch, SLO & Backup Drill Runbook (Phase 13)

## 1. SLO & Workload Model
- **Availability SLO:** 99.5% across `/health`, `/ready`, `/api/v1/properties`, `/api/v1/valuation`, and `/api/v1/chat/*`.
- **Latency Targets:** Search & RAG p95 ≤ 300ms (hard 800ms); ML serving p95 < 200ms; Multi-agent E2E p95 < 8s.
- **Health & Readiness:**
  - `GET /health` -> liveness (`200 ok`)
  - `GET /ready` -> PostgreSQL connectivity (`200 ready` / `503 degraded`)
  - `GET /api/v1/system/metrics` -> uptime, SLO target, and active model registries.

## 2. OWASP & Security Controls
- Server-side `HttpOnly` opaque session cookie (`propagent_session`) + double-submit `X-CSRF-Token`.
- Security headers enforced on all HTTP responses: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.
- 100% CNIC/phone redaction (`redact_pii`) before logging, prompt construction, OCR storage, and memory encryption.

## 3. Backup & Two-Phase Deletion Drill
1. Snapshot PostgreSQL + encrypted document bucket before release.
2. Verify restore onto staging database and confirm `alembic current` matches head.
3. Verify two-phase deletion (`DELETE /api/v1/documents/{id}` -> `GET /api/v1/deletions/{job_id}`) completes primary purge immediately and reconciles `backup_purge_status`.
