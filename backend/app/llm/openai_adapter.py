"""OpenAI adapter via Chat Completions REST API (httpx)."""

from typing import Any

import httpx

from app.llm.base import LLMClient, LLMMessage, LLMResponse
from app.llm.fallback import NoOpLLMClient


class OpenAILLMClient(LLMClient):
    """OpenAI adapter using the Chat Completions endpoint."""

    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 15.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds

    def is_available(self) -> bool:
        return bool(self.api_key)

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        if not self.is_available():
            return await NoOpLLMClient("Missing OPENAI_API_KEY").generate(
                messages, temperature=temperature, max_tokens=max_tokens
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    json=payload,
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            return LLMResponse(
                content=text,
                provider=self.provider_name,
                model=self.model,
                is_fallback=False,
                input_tokens=int(usage.get("prompt_tokens", 0)),
                output_tokens=int(usage.get("completion_tokens", 0)),
            )
        except Exception as exc:
            return await NoOpLLMClient(f"OpenAI request failed: {exc.__class__.__name__}").generate(
                messages, temperature=temperature, max_tokens=max_tokens
            )
