"""Sentence Transformers Cross-Encoder reranker provider."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from typing import Any

from app.observability.logging.logger import get_logger
from app.reranking.providers.base import RerankerProvider
from app.utils.errors import RerankError

logger = get_logger(__name__)


class CrossEncoderRerankerProvider(RerankerProvider):
    """Lazy-loading Cross-Encoder that scores query-document pairs."""

    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self._model_name = model_name
        self._device = device
        self._model: Any | None = None
        self._load_lock = threading.Lock()

    @property
    def model_name(self) -> str:
        """Configured model identifier."""
        return self._model_name

    @property
    def is_loaded(self) -> bool:
        """Whether the cross-encoder has been loaded."""
        return self._model is not None

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._load_lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import CrossEncoder
            except Exception as exc:  # pragma: no cover - dependency is pinned
                raise RerankError("sentence-transformers is required for reranking.") from exc
            try:
                self._model = CrossEncoder(self._model_name, device=self._device)
            except Exception as exc:
                raise RerankError(
                    f"Failed to load reranker model '{self._model_name}': {type(exc).__name__}"
                ) from exc
            logger.info(
                "reranker.model_loaded",
                extra={"model_name": self._model_name, "device": self._device},
            )
            return self._model

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """Score pairs ``(query, text)``."""
        if not texts:
            return []
        model = self._get_model()
        pairs = [(query, text) for text in texts]
        try:
            raw_scores = model.predict(pairs, show_progress_bar=False)
        except Exception as exc:
            raise RerankError(f"Reranker inference failed: {type(exc).__name__}") from exc
        try:
            scores = [float(score) for score in raw_scores]
        except Exception as exc:
            raise RerankError("Reranker returned non-numeric scores.") from exc
        if len(scores) != len(texts):
            raise RerankError(
                f"Reranker returned {len(scores)} scores for {len(texts)} documents."
            )
        if any(not math.isfinite(score) for score in scores):
            raise RerankError("Reranker returned non-finite scores.")
        return scores
