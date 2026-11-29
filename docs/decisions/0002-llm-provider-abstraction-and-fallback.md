# ADR 0002: Provider-Agnostic LLMClient and Deterministic Fallback

## Status
Accepted

## Context
Relying on a single LLM vendor or crashing when API keys are absent makes local evaluation, CI, and cost control fragile.

## Decision
- Define an abstract `LLMClient` interface (`backend/app/llm/base.py`) with adapters for Gemini (default), OpenAI, and local Ollama.
- Provide `NoOpLLMClient` (`backend/app/llm/fallback.py`) as a zero-key deterministic fallback, selected automatically when `LLM_PROVIDER=none` or when keys are missing/requests fail.
- Prohibit LLM arithmetic: LLMs only parse intent and phrase explanations from deterministic tool outputs.

## Consequences
- Every test suite and core workflow runs without external API keys.
- Switching LLM providers requires only environment variable changes.
