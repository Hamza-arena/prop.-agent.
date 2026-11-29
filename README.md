# PropAgent AI

AI-powered **real-estate research and decision-support system for Pakistan** (initial city: Lahore).

> **Product Boundary:** PropAgent AI is a decision-support tool, not a property dealer, lawyer, surveyor, or government verification service. Valuations are estimates with ranges; yields/ROI are assumption-based; anomaly scores are investigation signals; and OCR cannot prove legal authenticity.

## Quick Start (< 10 minutes)

1. Copy environment template:
   ```bash
   cp .env.example .env
   ```
   *(No LLM API key is required; the system runs in deterministic fallback mode when `LLM_PROVIDER=none` or when keys are unset.)*

2. Start the full stack (PostgreSQL 16 + pgvector, Redis, FastAPI, Celery worker, Next.js):
   ```bash
   make up
   ```

3. Verify health:
   - Backend API: `http://localhost:8000/api/v1/health`
   - OpenAPI Docs: `http://localhost:8000/docs`
   - Frontend Web App: `http://localhost:3000`

4. Run tests & linters:
   ```bash
   make test
   make lint
   ```

## Repository Structure

- `backend/` — FastAPI, SQLAlchemy 2 + Alembic, Celery, LangGraph agents, ML/retrieval/OCR pipelines
- `web/` — Next.js (App Router) + TypeScript + Tailwind CSS
- `data/` — Seed datasets (labelled illustrative), location alias dictionaries, golden retrieval sets
- `docs/` — Architecture, data dictionary, agent contracts, evaluation protocol, legal disclaimers, ADRs
