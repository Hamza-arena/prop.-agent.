# ADR 0001: Tech Stack and Monorepo Layout

## Status
Accepted

## Context
PropAgent AI requires a Python ML/data/agent backend alongside a responsive modern web dashboard, with reproducible local setup and CI.

## Decision
- Use a single monorepo with `backend/` (Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Celery, scikit-learn/XGBoost/CatBoost), `web/` (Next.js App Router, TypeScript, Tailwind CSS), `data/`, and `docs/`.
- Orchestrate local development via Docker Compose (`db`, `redis`, `api`, `worker`, `web`) and a root `Makefile`.

## Consequences
- Shared documentation, CI, and end-to-end verification live in one repository.
- Backend and frontend remain cleanly decoupled over versioned `/api/v1` HTTP contracts.
