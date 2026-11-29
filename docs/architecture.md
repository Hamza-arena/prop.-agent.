# PropAgent AI — System Architecture

## Overview
PropAgent AI is a modular real-estate research and decision-support platform for Pakistan (starting with Lahore residential properties: houses, plots, and apartments).

## Core Layers
1. **Presentation (`web/`)**: Next.js App Router dashboard + discovery + assistant UI (Navy/White/Green theme, Inter font).
2. **API & Auth (`backend/app/api/v1/`)**: Versioned FastAPI endpoints with uniform `ErrorResponse` and `X-Trace-ID` propagation.
3. **Orchestration & Agents (`backend/app/agents/`)**: Coordinated specialized agents (Orchestrator, Search, Valuation, Investment, Risk, Recommendation) communicating via strict Pydantic contracts (`AgentResult`).
4. **Deterministic Engines (`backend/app/ml/`, `retrieval/`, `ocr/`, `geo/`, `data_pipeline/`)**: All numeric calculations (yield, ROI, valuation, comparables, anomaly scores) are computed deterministically in code, never by LLMs.
5. **LLM Abstraction (`backend/app/llm/`)**: Provider-agnostic `LLMClient` supporting Gemini, OpenAI, Ollama, and a zero-key deterministic `NoOpLLMClient` fallback.
6. **Data & Async (`db/`, `workers/`)**: PostgreSQL 16 + pgvector for structured and vector storage, Redis + Celery for background jobs (ingestion, OCR, retraining, alerts).

## Non-Negotiable Guarantees
- **Evidence First:** Every claim/number links to `evidence_ids`.
- **Degraded Mode:** Missing LLM keys or failing downstream agents degrade gracefully with explicit warnings.
- **Product Boundaries:** Enforced centrally via `app/core/disclaimers.py` and the Orchestrator Verifier.
