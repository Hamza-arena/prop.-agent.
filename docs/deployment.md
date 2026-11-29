# Deployment Guide — PropAgent AI

## Production Architecture
- **Web:** Flask + Gunicorn (`app.wsgi:app`), Docker multi-stage non-root container (`backend/Dockerfile`).
- **Database:** PostgreSQL 16 + `pgvector` (e.g., Neon). Run `alembic upgrade head` before starting web traffic.
- **Cache / Queue / Rate Limiting:** Redis + Celery worker (`propagent-worker`) + nightly cron (`propagent-nightly-maintenance`).
- **Storage:** S3-compatible object storage (Cloudflare R2 / AWS S3) for uploaded documents and model artifacts.

## Required Production Environment Variables
- `APP_ENV=production`
- `DEBUG=false`
- `SECRET_KEY` (at least 32 random chars; default values are blocked by `validate_production_settings`)
- `FIELD_ENCRYPTION_KEY` & `DOCUMENT_ENCRYPTION_KEY` (32+ char keys for AES-256-GCM)
- `DATABASE_URL=postgresql+psycopg://...` (SQLite is blocked in production)
- `REDIS_URL=redis://...`

## Pre-Release Checklist
1. `alembic upgrade head`
2. `python scripts/verify_rubric_crud.py`
3. `pytest -v`
4. Confirm `/health` returns `200 {"status": "ok"}` and `/ready` returns `200 {"status": "ready"}`.
