"""Reranker service tests."""

from __future__ import annotations

import pytest

from app.observability.monitoring.metrics import MetricsRegistry
from app.reranking.reranker_service import RerankerService
from app.retrieval.models import RetrievedChunk
from app.utils.errors import RerankError
from tests.helpers import FakeRerankerProvider, make_settings


def _chunks() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id="a",
            document_id="d",
            text="unrelated weather report",
            metadata={"document_id": "d"},
            score=0.9,
            semantic_score=0.9,
            source="semantic",
            ranks={"semantic": 1},
            scores={"semantic": 0.9},
        ),
        RetrievedChunk(
            chunk_id="b",
            document_id="d",
            text="pandas eat bamboo",
            metadata={"document_id": "d"},
            score=0.5,
            semantic_score=0.5,
            source="semantic",
            ranks={"semantic": 2},
            scores={"semantic": 0.5},
        ),
        RetrievedChunk(
            chunk_id="c",
            document_id="d",
            text="pandas live in china and eat bamboo",
            metadata={"document_id": "d"},
            score=0.1,
            semantic_score=0.1,
            source="semantic",
            ranks={"semantic": 3},
            scores={"semantic": 0.1},
        ),
    ]


class RecordingReranker(FakeRerankerProvider):
    def __init__(self, scores=None, *, fail=False):
        super().__init__(fail=fail)
        self.scores = scores
        self.calls = []

    def score(self, query, texts):
        self.calls.append((query, list(texts)))
        if self.scores is not None:
            return list(self.scores)
        return super().score(query, texts)


def test_rerank_reorders_and_preserves_provenance() -> None:
    metrics = MetricsRegistry()
    provider = RecordingReranker()
    service = RerankerService(enabled=True, provider=provider, top_k=2, metrics=metrics)
    outcome = service.rerank("pandas live", _chunks())
    assert outcome.reranked is True
    assert outcome.model_name == "fake-reranker"
    assert outcome.error is None
    assert [item.chunk_id for item in outcome.results] == ["c", "b"]
    top = outcome.results[0]
    assert top.rerank_score == 2.0
    assert top.score == 2.0
    assert top.semantic_score == 0.1
    assert top.scores["rerank"] == 2.0
    assert top.ranks == {"semantic": 3, "rerank": 1}
    assert provider.calls[0][0] == "pandas live"
    assert len(provider.calls[0][1]) == 3
    # Original candidates are not mutated.
    assert _chunks()[0].rerank_score is None


def test_rerank_ties_keep_original_order() -> None:
    provider = RecordingReranker(scores=[1.0, 1.0, 1.0])
    service = RerankerService(enabled=True, provider=provider, top_k=3)
    outcome = service.rerank("q", _chunks())
    assert [item.chunk_id for item in outcome.results] == ["a", "b", "c"]


def test_rerank_empty_and_disabled() -> None:
    provider = RecordingReranker()
    service = RerankerService(enabled=True, provider=provider, top_k=2)
    empty = service.rerank("q", [])
    assert empty.results == []
    assert empty.reranked is False
    assert provider.calls == []

    disabled = RerankerService(enabled=False, provider=None, top_k=2)
    outcome = disabled.rerank("q", _chunks())
    assert outcome.reranked is False
    assert outcome.model_name is None
    assert [item.chunk_id for item in outcome.results] == ["a", "b"]


def test_rerank_fail_open_and_fail_closed() -> None:
    metrics = MetricsRegistry()
    failing = RecordingReranker(fail=True)
    open_service = RerankerService(enabled=True, provider=failing, top_k=2, fail_open=True, metrics=metrics)
    outcome = open_service.rerank("q", _chunks())
    assert outcome.reranked is False
    assert outcome.error is not None and "RuntimeError" in outcome.error
    assert [item.chunk_id for item in outcome.results] == ["a", "b"]
    assert metrics.snapshot()["counters"]["reranking_failures_total"]["value"] == 1

    wrong_count = RecordingReranker(scores=[1.0])
    with pytest.raises(RerankError):
        RerankerService(enabled=True, provider=wrong_count, fail_open=False).rerank("q", _chunks())

    with pytest.raises(ValueError):
        RerankerService(enabled=True, provider=None)


def test_from_settings() -> None:
    enabled = RerankerService.from_settings(make_settings_for("enabled", reranker_enabled=True))
    assert enabled.enabled is True
    assert enabled.provider is not None
    disabled = RerankerService.from_settings(make_settings_for("disabled", reranker_enabled=False))
    assert disabled.enabled is False
    assert disabled.model_name is None


def make_settings_for(name: str, **overrides):
    import tempfile
    from pathlib import Path


    root = Path(tempfile.mkdtemp(prefix=f"rerank-{name}-"))
    return make_settings(root, **overrides)
