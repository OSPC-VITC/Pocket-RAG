"""Embedding service wrapping a replaceable provider."""

from __future__ import annotations

import math
import time
from collections.abc import Sequence

from app.config import Settings
from app.embeddings.models import EmbeddingModelInfo
from app.embeddings.providers.base import EmbeddingProvider
from app.observability.logging.logger import get_logger
from app.utils.errors import ConfigurationError, EmbeddingError

logger = get_logger(__name__)


class EmbeddingService:
    """Batch document embeddings and query embeddings with dimension validation."""

    def __init__(self, provider: EmbeddingProvider, *, expected_dimension: int, batch_size: int = 32) -> None:
        if provider.dimension != expected_dimension:
            raise ConfigurationError(
                f"Embedding provider dimension ({provider.dimension}) does not match "
                f"configured embedding dimension ({expected_dimension})."
            )
        if batch_size <= 0:
            raise ConfigurationError("EMBEDDING_BATCH_SIZE must be positive.")
        self.provider = provider
        self.dimension = expected_dimension
        self.batch_size = batch_size

    @classmethod
    def from_settings(cls, settings: Settings, provider: EmbeddingProvider | None = None) -> EmbeddingService:
        """Create an embedding service from settings."""
        if provider is None:
            from app.embeddings.providers import create_embedding_provider

            provider = create_embedding_provider(settings)
        return cls(
            provider,
            expected_dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
        )

    @property
    def info(self) -> EmbeddingModelInfo:
        """Model identity recorded with indexed collections."""
        return EmbeddingModelInfo(
            provider=self.provider.provider_name,
            model_name=self.provider.model_name,
            dimension=self.dimension,
        )

    def _validate_vector(self, vector: Sequence[float], *, context: str) -> list[float]:
        try:
            result = [float(value) for value in vector]
        except Exception as exc:
            raise EmbeddingError(f"Embedding provider returned a non-numeric {context} vector.") from exc
        if len(result) != self.dimension:
            raise EmbeddingError(
                f"Embedding dimension mismatch for {context}: expected {self.dimension}, got {len(result)}."
            )
        if any(not math.isfinite(value) for value in result):
            raise EmbeddingError(f"Embedding provider returned non-finite values for {context}.")
        return result

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate embeddings for documents in bounded batches."""
        if not texts:
            return []
        started = time.perf_counter()
        vectors: list[list[float]] = []
        batch_count = 0
        for start in range(0, len(texts), self.batch_size):
            batch = list(texts[start : start + self.batch_size])
            batch_count += 1
            try:
                raw_vectors = self.provider.embed_documents(batch)
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError(f"Embedding provider failed: {type(exc).__name__}") from exc
            if len(raw_vectors) != len(batch):
                raise EmbeddingError(
                    f"Embedding provider returned {len(raw_vectors)} vectors for {len(batch)} documents."
                )
            for raw in raw_vectors:
                vectors.append(self._validate_vector(raw, context="document"))
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "embedding.documents_embedded",
            extra={
                "model_name": self.provider.model_name,
                "dimension": self.dimension,
                "document_count": len(texts),
                "batch_count": batch_count,
                "duration_ms": round(elapsed_ms, 2),
            },
        )
        return vectors

    def embed_query(self, query: str) -> list[float]:
        """Generate a query embedding and validate its dimension."""
        if not isinstance(query, str) or not query.strip():
            raise EmbeddingError("Cannot embed an empty query.")
        started = time.perf_counter()
        try:
            raw = self.provider.embed_query(query)
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError(f"Query embedding failed: {type(exc).__name__}") from exc
        vector = self._validate_vector(raw, context="query")
        logger.info(
            "embedding.query_embedded",
            extra={
                "model_name": self.provider.model_name,
                "dimension": self.dimension,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return vector
