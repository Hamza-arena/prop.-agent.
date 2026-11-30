# PropAgent AI — Master Specification (`AGENTS.md`)

## 0. Fixed Decisions (`[DEFAULT]`)

| Decision | Default |
|---|---|
| Stack | **Keep the Python AI/data core. Replace FastAPI + Next.js with one Flask application (Jinja2 + HTMX + Chart.js + Tailwind)** to satisfy the course rubric. (Unless user specifies `STACK=KEEP_FASTAPI_NEXT`.) |
| Roles | **Super Admin, Co-Admin, Sales Agent, Customer** ("Agent" always means the human sales agent; the AI team is "AI agents") |
| Cities | Any city, added by admin from the UI |
| Hosting | Docker, portable. Default: **Render** (web + worker + cron), **Neon** PostgreSQL with pgvector, Redis, S3-compatible storage (Cloudflare R2/S3), transactional email provider |
| Production data | **No demo data in production.** Synthetic data only in dev/staging, blocked in production by an environment guard |
| Data sources | Imports, manual entry, licensed adapters. No scraping |
| Document feature | "Document Completeness & Red-Flag Extraction" (no verification claims) |

---

## 1. Mission and product boundaries

Upgrade **PropAgent AI** into a production-grade **real-estate research + sales management platform for Pakistan**: customers search and get AI-backed valuation/investment/risk insight, make offers and track payments; sales agents manage inventory, customers, viewings, offers, bookings, sales and payments; admins manage users, roles, permissions, cities, data and see business dashboards.

Boundaries (enforced in code, UI copy and reports):
- Valuation is an **estimate with a range**; listing prices are **asking prices**.
- ROI/yield are assumption-based; never say "guaranteed", "higher returns", "risk-free". Approved line: "Better Investment Decisions".
- OCR cannot prove legal authenticity; never show "Verified"/"Legal Verification Complete"/"Safe". "Verified source" only for a data source an admin marked verified with a documented basis.
- Anomaly score = "needs review", never "fraud".
- Examples and empty states are labelled **"Illustrative — not real market data"**.

## 2. Engineering principles

1. **Do not break what works.** Before changing any module, write characterization tests that pin its current behaviour; refactor behind them.
2. Evidence first; no LLM arithmetic; Pydantic contracts between agents.
3. **Deny by default.** Every route and service call checks authentication and permission server-side. Hiding a button is not security.
4. Money is exact (`Numeric(14,2)` or integer PKR). Never float for new money columns.
5. Business integrity lives in the database (constraints, partial unique indexes, row locks) and in transactions.
6. Graceful degradation: AI failure gives partial results; sales/CRM keep working with AI off.
7. Honest metrics: report real results, including when the model loses to a baseline.
8. Production safety: no secrets in git/archives, no default credentials, no demo data in production, backward-compatible migrations.
9. Every change ships with tests and a docs note.

## 3. Existing code inventory → action

| Existing path | Action |
|---|---|
| `backend/app/agents/*`, `schemas/*` | **KEEP** (port the API calls to Flask services; do not rewrite agent logic) |
| `backend/app/services/investment.py`, `services/alerts.py` | **KEEP** |
| `backend/app/data_pipeline/*`, `geo/*`, `llm/*`, `ocr/*`, `reports/*` | **KEEP**, extend for multi-city and object storage |
| `backend/app/retrieval/*` | **REFACTOR** (SQL-side filters + FTS + pgvector) |
| `backend/app/ml/*` | **REFACTOR** (calibration, features, safe loading) |
| `backend/app/core/security.py` | **REPLACE** crypto (keep `sanitize_untrusted_text`, `redact_pii`) |
| `backend/app/api/v1/*.py` (13 FastAPI routers) | **PORT** to Flask blueprints that call shared service functions; delete after parity |
| `backend/app/db/models/*` | **EXTEND** (31 kept + 46 new; `locations` split into cities/areas/sub_areas) |
| `backend/app/db/migrations` | **EXTEND** with new Alembic revisions that preserve data |
| `web/` (Next.js) | **REPLACE** with Flask templates; delete `web/` only after Phase 2 parity is accepted |
| `docker-compose.yml`, `backend/Dockerfile`, `.github/workflows/ci.yml`, `Makefile` | **REWRITE** for production |
| `tests/unit`, `tests/e2e` | **KEEP**, extend |

## 4. Target stack and structure

**Backend:** Python 3.11, Flask (application factory + blueprints), SQLAlchemy 2 (keep the existing declarative `Base`; use Flask-SQLAlchemy with `model_class=Base` or plain sessions per request), Flask-Migrate/Alembic, Flask-Login (server sessions), Flask-WTF (forms, CSRF), Flask-Limiter (Redis), Flask-Talisman, `argon2-cffi`, `cryptography`, Celery + Beat (Redis), Pydantic v2, structlog, Sentry SDK, gunicorn.
**AI/ML (existing + fixes):** LangGraph, scikit-learn, XGBoost (+ CatBoost and SHAP only if actually used), PostgreSQL FTS + pgvector, `rapidfuzz`, Tesseract.
**Frontend:** Jinja2 with inheritance, Tailwind CSS (compiled), HTMX, Chart.js (vendored), Leaflet + OpenStreetMap, minimal vanilla JS.
**Quality:** pytest, Playwright, ruff, mypy, pre-commit, pip-audit, bandit, GitHub Actions, Docker multi-stage.

## 5. Pakistan and multi-city rules

- PKR with lakh/crore display (`PKR 85 Lakh`, `PKR 5.40 Crore`), exact value in tooltip; accept "2 crore", "85 lakh", "2.5cr".
- Units: Marla, Kanal, sq ft, sq yd. Keep `marla_sqft` and `kanal_marlas` per area.
- **Replace the single `locations` tree** with `cities → areas → sub_areas` via reversible Alembic data migration.
- **City onboarding wizard in the admin UI** (no code change).
- Per-city coverage gating: below `MIN_COMPS_FOR_VALUATION` records, valuation says "Insufficient data for this city/area".
- Taxes/fees never hardcoded: editable `cost_profiles` per city/province, placeholder values flagged "verify current rates".

## 6. Database: 77 tables (31 kept + 46 new; course minimum 40)

- **Kept (31):** research_sessions, agent_runs, agent_steps, reports, comparables, valuations, rent_estimates, cost_profiles, investment_scenarios, risk_flags, roles, users, consent_records, audit_log, documents, document_extractions, saved_properties, saved_searches, alerts, feedback, review_queue, model_registry, eval_runs, location_aliases, data_sources, ingestion_jobs, raw_listings, properties, listing_snapshots, property_features, property_embeddings.
- **Retired:** `locations` (migrated into `cities`/`areas`/`sub_areas`).
- **New (46):** Access (8), Geography (5), Inventory (6), CRM (9), Offers (3), Sales and payments (9), User features (3), System (3).
- **CRUD rule:** every table has CRUD via dedicated screen or generic admin CRUD, except documented append-only tables (`audit_log`, `login_attempts`, `property_status_history`, `offer_events`, `customer_activity`, `agent_steps`).

## 7. Authentication and sessions

Flask server sessions (`HttpOnly`, `Secure` in prod, `SameSite=Lax`), argon2id hashing, login throttling/lockout, CSRF, Post-Redirect-Get, Login/Logout/Register/Verify/Forgot/Reset/Change password/Profile/Active sessions.

## 8. Roles, permissions and access control

Roles: **Super Admin, Co-Admin, Sales Agent, Customer**.
Effective access = role permissions + user grants − user locks, filtered by city scope and expiry (`users.permissions_version` invalidates sessions immediately).
Co-Admin grant/lock UI with city scope, expiry, reason; safety rules (cannot delete/demote self, last Super Admin protected, re-auth for sensitive actions, `audit_log`).

## 9. CRM, Property Lifecycle, Offers, Waiting List, Sales, Payments, Dashboards, AI Hardening, Production Ops, Evaluation

All requirements in `AGENTS.md` Upgrade v3 §§9–17 apply in full.

## 10. Working Rules (the agent)

1. Plan before coding: each phase starts with an Implementation Plan artifact; wait for approval before big changes.
2. Characterization tests first, then change. Small vertical slices; run tests after each.
3. Never fabricate data, metrics or sources. Never hide a failing metric.
4. No secrets in git or archives; keep `.gitignore`/`.dockerignore` strict.
5. Every new route gets a permission decorator and role tests.
6. ADR for every significant decision; keep README current.
7. Every phase ends with a **Phase Report**: built, tested, deployed to staging, known limitations, next step.
8. If a rule here conflicts with a request, stop and ask.
9. UI work must follow `docs/DESIGN.md`.
