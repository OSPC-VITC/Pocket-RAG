"""Embedding service and provider tests."""

from __future__ import annotations

import pytest

from app.embeddings.embedding_service import EmbeddingService
from app.embeddings.providers import create_embedding_provider
from app.embeddings.providers.base import EmbeddingProvider
from app.embeddings.providers.sentence_transformer import SentenceTransformerEmbeddingProvider
from app.utils.errors import ConfigurationError, EmbeddingError
from tests.helpers import FakeEmbeddingProvider, make_settings


class BrokenEmbedding(EmbeddingProvider):
    provider_name = "broken"

    def __init__(self, dimension=16, *, short=False, bad_values=False, raise_error=False):
        self._dimension = dimension
        self.short = short
        self.bad_values = bad_values
        self.raise_error = raise_error

    @property
    def model_name(self) -> str:
        return "broken"

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts):
        if self.raise_error:
            raise RuntimeError("boom")
        if self.short:
            return [[0.0] * self._dimension for _ in texts[:-1]]
        if self.bad_values:
            return [[float("nan")] * self._dimension for _ in texts]
        return [[1.0] + [0.0] * (self._dimension - 1) for _ in texts]

    def embed_query(self, text):
        if self.raise_error:
            raise RuntimeError("boom")
        if self.bad_values:
            return [float("inf")] * self._dimension
        return [1.0] + [0.0] * (self._dimension - 1)


def test_dimension_mismatch_rejected() -> None:
    with pytest.raises(ConfigurationError):
        EmbeddingService(FakeEmbeddingProvider(8), expected_dimension=16)
    with pytest.raises(ConfigurationError):
        EmbeddingService(FakeEmbeddingProvider(16), expected_dimension=16, batch_size=0)


def test_batch_embedding_and_validation() -> None:
    provider = FakeEmbeddingProvider(16)
    service = EmbeddingService(provider, expected_dimension=16, batch_size=2)
    texts = ["one two", "three four", "five six"]
    vectors = service.embed_documents(texts)
    assert len(vectors) == 3
    assert all(len(vector) == 16 for vector in vectors)
    assert [len(call) for call in provider.document_calls] == [2, 1]
    assert service.embed_documents([]) == []
    assert service.info.model_name == "fake-embedding-16"
    assert service.info.dimension == 16
    query = service.embed_query("one two")
    assert len(query) == 16
    assert service.embed_query("one two") == vectors[0]


def test_empty_query_rejected() -> None:
    service = EmbeddingService(FakeEmbeddingProvider(16), expected_dimension=16)
    with pytest.raises(EmbeddingError):
        service.embed_query("   ")


def test_provider_failures_and_invalid_outputs() -> None:
    with pytest.raises(EmbeddingError):
        EmbeddingService(BrokenEmbedding(raise_error=True), expected_dimension=16).embed_documents(["a"])
    with pytest.raises(EmbeddingError):
        EmbeddingService(BrokenEmbedding(raise_error=True), expected_dimension=16).embed_query("a")
    with pytest.raises(EmbeddingError, match="returned 0 vectors"):
        EmbeddingService(BrokenEmbedding(short=True), expected_dimension=16).embed_documents(["a"])
    with pytest.raises(EmbeddingError, match="non-finite"):
        EmbeddingService(BrokenEmbedding(bad_values=True), expected_dimension=16).embed_documents(["a"])
    with pytest.raises(EmbeddingError, match="non-finite"):
        EmbeddingService(BrokenEmbedding(bad_values=True), expected_dimension=16).embed_query("a")


def test_provider_factory(case_root) -> None:
    settings = make_settings(case_root, embedding_provider="sentence-transformers")
    provider = create_embedding_provider(settings)
    assert isinstance(provider, SentenceTransformerEmbeddingProvider)
    assert provider.model_name == settings.embedding_model
    assert provider.dimension == settings.embedding_dimension
    assert provider.is_loaded is False

    bad = make_settings(case_root, embedding_provider="openai")
    with pytest.raises(ConfigurationError, match="Unsupported EMBEDDING_PROVIDER"):
        create_embedding_provider(bad)
