"""LLM provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from app.generation.models import LLMCompletion


class LLMProvider(ABC):
    """Replaceable chat-completion provider."""

    provider_name: ClassVar[str] = "base"

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @property
    def configured(self) -> bool:
        """Whether the provider has the credentials it needs."""
        return True

    @abstractmethod
    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        json_mode: bool = True,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMCompletion:
        """Generate a completion for chat-style messages."""

    def close(self) -> None:
        """Release provider resources (optional)."""
        return None
