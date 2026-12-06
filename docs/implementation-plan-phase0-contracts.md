# Implementation Plan — Phase 0 Contract and Migration Foundation

**Baseline:** `docs/spec_package_v2_4_3/` (PropAgent aligned specification package v2.4.3)  
**Authorization:** User directed that this package be the updated baseline, asked to start building, and granted full authority.  
**Current project state:** Existing Flask/SQLAlchemy behavior is preserved alongside the new FastAPI operations API and Next.js preview. The database work adds two Alembic revisions; pre-existing user changes and datasets remain in the worktree.

## Architecture conflict and decision

The workspace `AGENTS.md` defaults to Flask. The updated package locks the target as a FastAPI modular monolith with separately deployable workers. Options:

1. Keep Flask and translate the package contracts to Flask. This minimizes immediate change but conflicts with the selected v2.4.3 baseline.
2. Align the backend with the package's FastAPI modular-monolith architecture while preserving existing behavior behind characterization tests. **Recommended and selected**, because the user selected this package as the project baseline and authorized implementation.
3. Operate Flask and FastAPI side by side. This allows gradual migration but creates duplicate routing, authentication, and operational surfaces without support in the baseline.

Record this as an ADR before application architecture changes. Phase 0 adds the FastAPI health/readiness surface and a Next.js foundation preview while preserving the Flask application for a later parity migration. Business API routes are not claimed as implemented by the generated contracts.

## Scope and sequence

1. Preserve and index the supplied specification artifacts; capture current repository state and avoid modifying pre-existing user changes.
2. Produce a canonical registry for the 45 reconciled entities, explicit aliases, and SRS traceability links; make `sync_check.py` validate that registry and all four artifacts.
3. Characterize current DB behavior and inspect current Alembic history before schema edits.
4. Generate backward-compatible, reversible Alembic migrations for the v2.4.3 schema delta, including PostgreSQL-only `property_media` constraints/triggers and deterministic lock protocol. Keep SQLite unit-test behavior explicit.
5. Replace transitional generic API schemas with typed Pydantic v2 request/response contracts; retain the 110-operation method-level OpenAPI inventory and RBAC extensions.
6. Add executable contract checks, SQLite migration upgrade/downgrade checks, PostgreSQL migration/concurrency verification in CI, a negative permission-matrix test, and a running API/web preview smoke check.
7. Report artifact status separately as Defined / Generated / Validated / Executed / Approved. Do not mark the phase gate complete until CI, acceptance criteria, and a working demo pass; record owner approvals and unresolved SRS decisions without inventing them.

## Acceptance criteria

- 45 unique canonical entities resolve from the actual SRS entity list plus explicit extensions and aliases.
- SRS, Master Spec, OpenAPI, migrations, and traceability inventory reconcile with no silent endpoint or entity drops.
- Each OpenAPI operation has a typed request/response contract, method-level permission and allowed roles; static RBAC validation is green.
- Migrations are reversible and execute against the supported PostgreSQL version; `property_media` uniqueness and deferred invariant pass concurrency tests.
- FastAPI health/readiness and the Next.js preview pass real HTTP smoke checks; readiness confirms the configured database connection.
- Existing behaviors are pinned by characterization tests before changing affected application modules.
- CI is green, the PostgreSQL migration/concurrency test passes, baseline approvals are recorded, and a working preview is available before moving to Phase 1.

## Later route security gates

Runtime authentication, authorization, ownership, assigned-case, consent, and anti-enumeration tests must exercise real HTTP requests before their corresponding business routes are exposed. The v2.4.3 build plan places authentication in Phase 1; contract generation alone does not satisfy those route gates.

## Risks and open gates

- The source SRS and proposed SRS approvals, privacy/data-owner decisions, retention periods, and pilot assumptions are not evidenced as approved. User authorization lets implementation proceed but does not fabricate those approvals.
- Current application code and migrations may not map cleanly to the 45-entity target; migrations must preserve existing data and be tested against a copy or disposable database.
- The working tree already has modifications in `backend/app/agents/orchestrator/graph.py`, `backend/app/data_pipeline/coverage.py`, `backend/app/ml/artifacts/valuation_xgb-conformal-v1.pkl`, plus untracked datasets. These are out of scope and will be preserved.
- The added 48 MB Zameen CSV is input data, not an authorized source/license record. It will not be ingested into production or represented as verified market data by this phase.

## Immediate next step

Finish the remaining Phase 0 gates: run the full CI workflow against PostgreSQL 16, verify Compose and preview in CI, and record required baseline approvals. Do not begin Phase 1 until CI, acceptance criteria, and the demo are green.

## Progress update

- The ZIP package is preserved under `docs/spec_package_v2_4_3/`; canonical working copies live at `docs/MASTER_SPEC.md`, `docs/SRS_v1.0.1_PROPOSED.md`, `docs/openapi.yaml`, and `docs/traceability/srs_api_traceability.csv`. Static sync detects drift between working copies and the preserved package.
- The architecture ADR, canonical entity registry, and repo-level static sync/RBAC checks are in place; both static checks pass.
- All 48 JSON request-body operations map to 45 strict Pydantic request models; all 99 JSON response operations map to 69 Pydantic response models. The generated working OpenAPI preserves all 110 operation IDs, paths, permissions, roles, and status codes while removing transitional `GenericObject`/`ApiObject` placeholders. `scripts/export_api_contracts.py --check` and executable mapping/boundary tests pass. `docs/API_CONTRACTS.md` records current coverage and limits.
- Additive Alembic revisions add `listings`, `media`, `property_media`, the 21 previously missing canonical entities, and nullable canonical links/metadata on legacy tables. They preserve exact `Numeric(14,2)` asking prices, PostgreSQL 15+ `NULLS NOT DISTINCT`, advisory locking, and the deferred primary-media invariant. A disposable SQLite upgrade/downgrade test passed with pre-existing role/model rows preserved, defaulted added fields checked, and downgrade refusal verified for populated new tables. The legacy duplicate-save behavior is characterized; the new migration refuses unresolved duplicates before its DDL, preserves them, then adds two partial uniqueness rules. Existing `property_images` data is untouched; no speculative backfill was attempted.
- Characterization test pins the old `property_images` schema. Full backend tests: 70 passed. Ruff passes; mypy passes for 115 files. The suite also fixed an existing UI-check false positive where a numeric HTML entity was mistaken for a CSS colour.
- The canonical registry is now fully represented in ORM metadata: 44 exact canonical names plus the documented `model_registry` → `model_versions` alias resolve all 45 entities; 57 existing non-canonical tables remain preserved.
- A second additive revision adds the 21 missing canonical entities and nullable canonical links/metadata on legacy tables. Migration contract test upgrades from the pre-change revision, verifies pre-existing rows survive, verifies safe defaults for new required columns, and verifies data-bearing downgrade refusal; the complete SQLite upgrade/downgrade path passes.
- At this point in the work, still open: PostgreSQL migration and `property_media` trigger/concurrency execution, runtime API behavior, preview, and baseline acceptance. Docker and `psql` were unavailable locally; CI has PostgreSQL 16 service configured.
- Added `scripts/verify_v243_postgres.py` and wired it immediately after `alembic upgrade head` in CI. It checks `Numeric(14,2)` preservation, PostgreSQL 15 `NULLS NOT DISTINCT`, one-primary uniqueness, the deferred one-primary invariant, valid deferred gallery assembly, and two simultaneous competing primary writes. This check is implemented and linted/typechecked but has not executed locally because PostgreSQL, Docker, and `DATABASE_URL` are unavailable; the Phase 0 gate remains open until the PostgreSQL CI job runs green.
- Later local verification supersedes the earlier counts below: see the current run recorded after the FastAPI and Next.js preview changes. Local checks do not claim PostgreSQL migration execution, CI success, Docker image execution, or stakeholder approval.
- FastAPI exposes typed `/health` (liveness) and `/ready` (database readiness), validates/creates a UUID trace ID, and restricts CORS to configured frontend origins. Four TestClient tests cover liveness without a DB connection, trace handling, typed readiness/OpenAPI, and CORS.
- Added a Next.js 16 + React 19 + Tailwind 4 foundation preview. Its empty state explicitly says no market data is loaded; it polls live API/readiness endpoints and does not invent listing metrics. Package-lock installation, typecheck, production build, `npm audit` (0 vulnerabilities), and a local HTTP smoke check passed.
- Docker Compose now runs PostgreSQL/pgvector, Redis, FastAPI, Next.js, and workers without default passwords. The preserved Flask interface remains available through a `legacy` profile. Compose YAML parses locally; Docker is unavailable here, so container builds remain unexecuted.
- CI now builds and audits the frontend, validates Compose, applies migrations on PostgreSQL 16, verifies media uniqueness/deferred/concurrent-write invariants, smoke-tests the running preview, and runs lint, typing, security checks, and all tests. CI has not yet run against the remote PostgreSQL service.
- Permission-matrix tests now prove the checker rejects an injected unauthorized role. The complete backend suite passes with 85 tests; Ruff passes for backend and documentation scripts; mypy passes for 121 source files; OpenAPI export, spec sync, and permission checks pass. PostgreSQL migration execution, Docker execution, CI, and required baseline approvals remain open gates.
