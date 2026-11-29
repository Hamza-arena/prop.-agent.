"""Factory for selecting the configured LLMClient or deterministic fallback."""

import structlog

from app.core.config import Settings, get_settings
from app.llm.base import LLMClient
from app.llm.fallback import NoOpLLMClient
from app.llm.gemini import GeminiLLMClient
from app.llm.ollama import OllamaLLMClient
from app.llm.openai_adapter import OpenAILLMClient

logger = structlog.get_logger(__name__)


def get_llm_client(settings: Settings | None = None) -> LLMClient:
    """Return the configured LLM client, falling back to NoOpLLMClient if unavailable."""
    cfg = settings or get_settings()

    if cfg.llm_provider == "gemini":
        client: LLMClient = GeminiLLMClient(
            api_key=cfg.gemini_api_key,
            model=cfg.llm_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
        if client.is_available():
            return client
        logger.warning("llm_fallback_selected", requested="gemini", reason="missing_api_key")
        return NoOpLLMClient("GEMINI_API_KEY not set")

    if cfg.llm_provider == "openai":
        client = OpenAILLMClient(
            api_key=cfg.openai_api_key,
            model=cfg.llm_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
        if client.is_available():
            return client
        logger.warning("llm_fallback_selected", requested="openai", reason="missing_api_key")
        return NoOpLLMClient("OPENAI_API_KEY not set")

    if cfg.llm_provider == "ollama":
        return OllamaLLMClient(
            base_url=cfg.ollama_base_url,
            model=cfg.llm_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    return NoOpLLMClient("LLM_PROVIDER set to none")
