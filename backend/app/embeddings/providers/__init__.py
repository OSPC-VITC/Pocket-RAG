"""Embedding provider factory."""

from __future__ import annotations

from app.config import Settings
from app.embeddings.providers.base import EmbeddingProvider
from app.embeddings.providers.sentence_transformer import SentenceTransformerEmbeddingProvider
from app.utils.errors import ConfigurationError


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Create the configured embedding provider."""
    provider = settings.embedding_provider.strip().lower().replace("-", "_")
    if provider in {"sentence_transformers", "sentence_transformer", "st"}:
        return SentenceTransformerEmbeddingProvider(
            model_name=settings.embedding_model,
            dimension=settings.embedding_dimension,
            device=settings.embedding_device,
            batch_size=settings.embedding_batch_size,
        )
    raise ConfigurationError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. "
        "Supported providers: sentence_transformers."
    )


__all__ = ["EmbeddingProvider", "SentenceTransformerEmbeddingProvider", "create_embedding_provider"]
