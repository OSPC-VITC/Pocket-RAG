"""Reranker provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class RerankerProvider(ABC):
    """Replaceable cross-encoder style reranking provider."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured reranker model identifier."""

    @abstractmethod
    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """Score query-document pairs (higher means more relevant)."""
