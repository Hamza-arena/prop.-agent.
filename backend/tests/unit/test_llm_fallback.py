"""Tests for provider-agnostic LLMClient and deterministic fallback."""

import pytest

from app.core.config import Settings
from app.llm.base import LLMMessage
from app.llm.factory import get_llm_client
from app.llm.fallback import NoOpLLMClient


def test_factory_returns_fallback_when_provider_none() -> None:
    client = get_llm_client(Settings(llm_provider="none"))
    assert isinstance(client, NoOpLLMClient)
    assert client.is_available() is True


def test_factory_falls_back_when_gemini_key_missing() -> None:
    client = get_llm_client(Settings(llm_provider="gemini", gemini_api_key=""))
    assert isinstance(client, NoOpLLMClient)


def test_factory_falls_back_when_openai_key_missing() -> None:
    client = get_llm_client(Settings(llm_provider="openai", openai_api_key=""))
    assert isinstance(client, NoOpLLMClient)


@pytest.mark.asyncio
async def test_fallback_generate_returns_deterministic_response() -> None:
    client = NoOpLLMClient()
    resp = await client.generate([LLMMessage(role="user", content="Find 10 marla house in DHA")])
    assert resp.is_fallback is True
    assert resp.provider == "fallback"
    assert "AI explanations unavailable" in resp.content
    assert len(resp.warnings) == 1
