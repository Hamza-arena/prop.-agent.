"""Local Ollama adapter via HTTP API (httpx)."""

from typing import Any

import httpx

from app.llm.base import LLMClient, LLMMessage, LLMResponse
from app.llm.fallback import NoOpLLMClient


class OllamaLLMClient(LLMClient):
    """Local Ollama adapter."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.1",
        timeout_seconds: float = 20.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def is_available(self) -> bool:
        return bool(self.base_url)

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        if not self.is_available():
            return await NoOpLLMClient("Missing OLLAMA_BASE_URL").generate(
                messages, temperature=temperature, max_tokens=max_tokens
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
            text = data.get("message", {}).get("content", "")
            return LLMResponse(
                content=text,
                provider=self.provider_name,
                model=self.model,
                is_fallback=False,
                input_tokens=int(data.get("prompt_eval_count", 0)),
                output_tokens=int(data.get("eval_count", 0)),
            )
        except Exception as exc:
            return await NoOpLLMClient(f"Ollama request failed: {exc.__class__.__name__}").generate(
                messages, temperature=temperature, max_tokens=max_tokens
            )
