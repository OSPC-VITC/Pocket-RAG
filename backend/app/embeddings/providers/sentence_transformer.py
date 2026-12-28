"""Sentence Transformers embedding provider."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from typing import Any

from app.embeddings.providers.base import EmbeddingProvider
from app.observability.logging.logger import get_logger
from app.utils.errors import EmbeddingError

logger = get_logger(__name__)


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Lazy-loading Sentence Transformers provider.

    The model is loaded once per process and reused for all requests. Embeddings
    are L2-normalized so cosine similarity is well defined.
    """

    provider_name = "sentence_transformers"

    def __init__(
        self,
        model_name: str,
        dimension: int = 384,
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        if dimension <= 0:
            raise ValueError("embedding dimension must be positive")
        self._model_name = model_name
        self._dimension = dimension
        self._device = device
        self._batch_size = batch_size
        self._model: Any | None = None
        self._load_lock = threading.Lock()

    @property
    def model_name(self) -> str:
        """Configured model identifier."""
        return self._model_name

    @property
    def dimension(self) -> int:
        """Expected embedding dimensionality."""
        return self._dimension

    @property
    def is_loaded(self) -> bool:
        """Whether the underlying model has been loaded."""
        return self._model is not None

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._load_lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
            except Exception as exc:  # pragma: no cover - dependency is pinned
                raise EmbeddingError("sentence-transformers is not installed or failed to import.") from exc
            try:
                model = SentenceTransformer(self._model_name, device=self._device)
                actual = model.get_sentence_embedding_dimension()
                if actual is not None and int(actual) != self._dimension:
                    raise EmbeddingError(
                        f"Embedding model '{self._model_name}' produces {actual} dimensions, "
                        f"but EMBEDDING_DIMENSION is configured as {self._dimension}."
                    )
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError(
                    f"Failed to load embedding model '{self._model_name}': {type(exc).__name__}"
                ) from exc
            self._model = model
            logger.info(
                "embedding.model_loaded",
                extra={"model_name": self._model_name, "dimension": self._dimension, "device": self._device},
            )
            return model

    def _validate_vectors(self, raw: Any, expected_count: int) -> list[list[float]]:
        try:
            vectors = [[float(value) for value in vector] for vector in raw]
        except Exception as exc:
            raise EmbeddingError("Embedding model returned a non-numeric result.") from exc
        if len(vectors) != expected_count:
            raise EmbeddingError(
                f"Embedding model returned {len(vectors)} vectors for {expected_count} inputs."
            )
        for vector in vectors:
            if len(vector) != self._dimension:
                raise EmbeddingError(
                    f"Embedding dimension mismatch: expected {self._dimension}, got {len(vector)}."
                )
            if any(not math.isfinite(value) for value in vector):
                raise EmbeddingError("Embedding model returned non-finite values.")
        return vectors

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of documents with normalized embeddings."""
        if not texts:
            return []
        model = self._get_model()
        try:
            raw = model.encode(
                list(texts),
                batch_size=self._batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(f"Embedding inference failed: {type(exc).__name__}") from exc
        return self._validate_vectors(raw, len(texts))

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query."""
        vectors = self.embed_documents([text])
        return vectors[0]
