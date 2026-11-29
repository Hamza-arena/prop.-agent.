"""Base protocol and schemas for provider-agnostic LLM calls."""

from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field


class LLMMessage(BaseModel):
    """Single chat message."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMResponse(BaseModel):
    """Normalized response from an LLM provider or deterministic fallback."""

    content: str
    provider: str
    model: str
    is_fallback: bool = False
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class LLMClient(ABC):
    """Abstract interface for LLM providers."""

    provider_name: str = "base"

    @abstractmethod
    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Generate a completion from structured messages."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this provider is configured and ready."""
