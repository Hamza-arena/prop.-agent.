# PropAgent AI — Real-Estate Research & Sales Management Platform

PropAgent AI is a Flask-based real-estate research, valuation, CRM, and sales management platform built for Pakistan (`PKR` lakh/crore, Marla/Kanal/sq ft, multi-city onboarding).

> **Product Boundaries:** Decision-support only. Valuations are estimates with conformal intervals; listing prices are asking prices; ROI/yield are assumption-based (never guaranteed); document OCR performs Completeness & Red-Flag Extraction only (never legal verification).

## Architecture
- **Web Application:** Single Flask app (`app.flask_app:create_flask_app`, `app.wsgi:app`) using Jinja2, Tailwind CSS, HTMX, Chart.js, and Leaflet.
- **Database:** PostgreSQL 16 + `pgvector` (78 registered tables across 8 Alembic migrations; SQLite in-memory supported for unit tests).
- **Security & RBAC:** Argon2id password hashing, AES-256-GCM field/document encryption, server-side sessions, CSRF protection, rate limiting, and deny-by-default permissions across 4 roles (`super_admin`, `co_admin`, `sales_agent`, `customer`) with Co-Admin scoped overrides.
- **AI & ML Core:** LangGraph multi-agent orchestrator, deterministic financial calculator, hybrid retrieval (SQL filters + BM25/FTS + embeddings + RRF), XGBoost + split-conformal valuation with SHA-256 artifact verification and `ML_LITE_MODE`.
- **Sales & CRM:** Property lifecycle state machine (`available -> under_offer -> booked -> sold`), encrypted customer 360, ranked offers & waiting list, atomic booking/sale conversion, installment plans, sequential receipts, voids/refunds, cancellations, and 12-chart role-scoped dashboards.

## Creating the First Admin
No default admin credentials exist in code, `.env.example`, or seed data. After registering your account via `/register`, promote it safely using the idempotent Flask CLI (or create one interactively via `getpass` with a minimum 12-character password):

```bash
# Local (inside backend/)
flask --app wsgi:app create-superadmin --email <your-email>

# Docker
docker compose exec web flask --app wsgi:app create-superadmin --email <your-email>
```

## Quick Verification (Local)
```bash
cd backend
.venv\Scripts\python.exe -m ruff check app tests eval scripts
.venv\Scripts\python.exe -m mypy app eval
.venv\Scripts\python.exe scripts/verify_rubric_crud.py
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe -m eval.run_eval
```

## Documentation
- [Rubric Compliance Matrix](docs/rubric-compliance.md)
- [Evaluation Comparison](docs/eval-comparison.md)
- [Deployment Guide](docs/deployment.md)
- [Operations Runbook](docs/runbook.md)
