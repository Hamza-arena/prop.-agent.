"""Deterministic no-key fallback LLM client for degraded mode."""

from app.llm.base import LLMClient, LLMMessage, LLMResponse


class NoOpLLMClient(LLMClient):
    """Deterministic fallback when no LLM API key or local model is configured."""

    provider_name = "fallback"

    def __init__(self, reason: str = "No LLM provider configured") -> None:
        self.reason = reason

    def is_available(self) -> bool:
        return True

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        last_user = next(
            (m.content.strip() for m in reversed(messages) if m.role == "user"),
            "",
        )
        summary = (
            "AI explanations unavailable (running in deterministic mode). "
            f"Query received: {last_user[:160]}"
            if last_user
            else "AI explanations unavailable (running in deterministic mode)."
        )
        return LLMResponse(
            content=summary,
            provider=self.provider_name,
            model="deterministic-fallback-v1",
            is_fallback=True,
            warnings=[f"Degraded mode active: {self.reason}"],
        )
