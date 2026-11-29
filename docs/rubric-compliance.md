# PropAgent AI — Course & Production Rubric Compliance Matrix

## Stack & Architecture
- **Web Framework:** Single Flask application (Jinja2 + HTMX + Tailwind CSS + Chart.js + Leaflet), SQLAlchemy 2, Alembic migrations, Flask-Login server sessions, Flask-WTF CSRF, Flask-Limiter, Flask-Talisman.
- **Database:** PostgreSQL 16 + `pgvector` (77+ tables; course minimum 40).

## Table & CRUD Coverage
Every table in `app.db.models` is accessible via a dedicated UI screen or the permission-gated Admin Data Explorer (`/admin/crud/<table_name>`, requiring `admin.settings.manage`), except the 6 documented append-only audit/history tables:
1. `audit_log` — read-only at `/admin/audit` and `/admin/crud/audit_log`
2. `login_attempts` — read-only at `/admin/crud/login_attempts`
3. `property_status_history` — read-only at `/admin/crud/property_status_history`
4. `offer_events` — read-only at `/admin/crud/offer_events`
5. `customer_activity` — read-only at `/admin/crud/customer_activity`
6. `agent_steps` — read-only at `/admin/crud/agent_steps`

## Verification Script
Run from `backend/`:
```bash
python scripts/verify_rubric_crud.py
```
