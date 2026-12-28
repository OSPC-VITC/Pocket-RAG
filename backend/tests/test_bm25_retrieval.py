"""Persistent BM25, RRF fusion, hybrid and retrieval service tests."""

from __future__ import annotations

import json

import pytest

from app.embeddings.embedding_service import EmbeddingService
from app.reranking.reranker_service import RerankerService
from app.retrieval.bm25.bm25_index import BM25Document
from app.retrieval.bm25.json_bm25_index import JsonFileBM25Index
from app.retrieval.bm25.tokenizer import tokenize
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.hybrid.hybrid_retriever import HybridRetriever
from app.retrieval.models import RetrievedChunk
from app.retrieval.retrieval_service import RetrievalService
from app.utils.errors import BM25IndexError, RerankError, RetrievalError
from tests.helpers import (
    FakeEmbeddingProvider,
    FakeRerankerProvider,
    InMemoryVectorStore,
    make_settings,
)


def _bm25_docs() -> list[BM25Document]:
    return [
        BM25Document(
            chunk_id="c1",
            document_id="d1",
            text="Pandas eat bamboo in mountain forests",
            metadata={"document_id": "d1", "category": "animals", "chunk_index": 0, "page_number": 1},
        ),
        BM25Document(
            chunk_id="c2",
            document_id="d1",
            text="Penguins swim in cold oceans and eat fish",
            metadata={"document_id": "d1", "category": "animals", "chunk_index": 1, "page_number": 2},
        ),
        BM25Document(
            chunk_id="c3",
            document_id="d2",
            text="Quarterly revenue and budget planning for finance teams",
            metadata={"document_id": "d2", "category": "finance", "chunk_index": 0, "page_number": None},
        ),
        BM25Document(
            chunk_id="c4",
            document_id="d2",
            text="Budget review and revenue forecasting",
            metadata={"document_id": "d2", "category": "finance", "chunk_index": 1, "page_number": None},
        ),
    ]


def test_tokenizer_modes() -> None:
    assert tokenize("Hello, World! Hello_again", "simple") == ["hello", "world", "hello", "again"]
    assert tokenize("Hello,  WORLD", "whitespace") == ["hello,", "world"]
    with pytest.raises(ValueError):
        tokenize("x", "ngram")


def test_bm25_persist_search_and_reload(case_root) -> None:
    path = case_root / "bm25.json"
    index = JsonFileBM25Index(path, variant="okapi", k1=1.5, b=0.75)
    assert index.health_check() is True
    assert index.count() == 0
    assert index.search("pandas") == []
    index.add_documents(_bm25_docs())
    assert index.count() == 4

    hits = index.search("pandas bamboo", top_k=3)
    assert hits
    assert hits[0].chunk_id == "c1"
    assert hits[0].source == "bm25"
    assert hits[0].bm25_score is not None and hits[0].bm25_score > 0
    assert hits[0].ranks == {"bm25": 1}
    assert hits[0].metadata["category"] == "animals"

    reloaded = JsonFileBM25Index(path, variant="okapi", k1=1.5, b=0.75)
    assert reloaded.count() == 4
    assert reloaded.search("penguins oceans")[0].chunk_id == "c2"

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["params"] == {"tokenization": "simple", "k1": 1.5, "b": 0.75, "variant": "okapi"}
    assert len(payload["documents"]) == 4


def test_bm25_filters_and_deletion(case_root) -> None:
    index = JsonFileBM25Index(case_root / "bm25.json")
    index.add_documents(_bm25_docs())
    finance = index.search("planning forecasting", filters={"category": "finance"})
    assert {hit.chunk_id for hit in finance} == {"c3", "c4"}
    in_filter = index.search("planning", filters={"document_id": {"$in": ["d1", "d2"]}})
    assert in_filter
    assert index.search("budget", filters={"category": "missing"}) == []

    assert index.delete_documents(ids=["c1", "unknown"]) == 1
    assert index.delete_documents(filters={"category": "finance"}) == 2
    assert index.delete_documents(document_id="d1") == 1
    assert index.count() == 0
    assert len(index.get_documents()) == 0
    with pytest.raises(BM25IndexError):
        index.delete_documents()

    index.add_documents(_bm25_docs())
    assert len(index.get_documents(document_id="d1")) == 2
    assert [doc.chunk_id for doc in index.get_documents(document_id="d1")] == ["c1", "c2"]
    index.rebuild([_bm25_docs()[0]])
    assert index.count() == 1
    assert index.search("   ") == []
    assert index.search("pandas", top_k=0) == []


def test_bm25_filters_operators(case_root) -> None:
    index = JsonFileBM25Index(case_root / "bm25.json")
    index.add_documents(_bm25_docs())
    assert index.search("forecasting", filters={"document_id": {"$ne": "d2"}}) == []
    assert index.search("forecasting", filters={"chunk_index": {"$gte": 1}, "category": "finance"})
    assert index.search("pandas", filters={"page_number": {"$lte": 1}})
    assert index.search("pandas", filters={"page_number": {"$gt": 1}}) == []
    assert index.search("pandas", filters={"page_number": {"$lt": 2}})
    assert index.search("pandas", filters={"page_number": {"$gte": "not-number"}}) == []


def test_bm25_variants(case_root) -> None:
    for variant, tokenization in (("plus", "simple"), ("l", "whitespace"), ("okapi", "simple")):
        index = JsonFileBM25Index(
            case_root / f"bm25-{variant}.json", variant=variant, tokenization=tokenization
        )
        index.add_documents(_bm25_docs())
        hits = index.search("quarterly forecasting")
        assert hits
        assert hits[0].chunk_id in {"c3", "c4"}


def test_bm25_invalid_configuration_and_corrupt_file(case_root) -> None:
    with pytest.raises(ValueError):
        JsonFileBM25Index(case_root / "x.json", variant="bad")
    with pytest.raises(ValueError):
        JsonFileBM25Index(case_root / "x.json", tokenization="bad")

    path = case_root / "corrupt.json"
    path.write_text("{not valid json", encoding="utf-8")
    index = JsonFileBM25Index(path)
    assert index.health_check() is False
    with pytest.raises(BM25IndexError):
        index.search("anything")
    with pytest.raises(BM25IndexError):
        index.count()

    bad_structure = case_root / "bad.json"
    bad_structure.write_text(json.dumps({"documents": "wrong"}), encoding="utf-8")
    with pytest.raises(BM25IndexError):
        JsonFileBM25Index(bad_structure).count()


def test_bm25_ignores_empty_token_documents(case_root) -> None:
    index = JsonFileBM25Index(case_root / "empty.json")
    index.add_documents([BM25Document(chunk_id="e", document_id="d", text="!!!")])
    assert index.search("anything") == []
    assert index.count() == 1


def _chunk(chunk_id: str, *, semantic=None, bm25=None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        text=f"text {chunk_id}",
        semantic_score=semantic,
        bm25_score=bm25,
        score=semantic if semantic is not None else (bm25 or 0.0),
        source="semantic" if semantic is not None else "bm25",
        ranks={"semantic" if semantic is not None else "bm25": 1},
        scores={"semantic" if semantic is not None else "bm25": semantic if semantic is not None else (bm25 or 0.0)},
    )


def test_rrf_scores_order_and_deduplication() -> None:
    semantic = [_chunk("a", semantic=0.9), _chunk("b", semantic=0.8), _chunk("c", semantic=0.7)]
    bm25 = [_chunk("b", bm25=5.0), _chunk("c", bm25=4.0), _chunk("d", bm25=3.0)]
    fused = reciprocal_rank_fusion({"semantic": semantic, "bm25": bm25}, k=60)
    assert [item.chunk_id for item in fused] == ["b", "c", "a", "d"]
    scores = {item.chunk_id: item.rrf_score for item in fused}
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["c"] == pytest.approx(1 / 63 + 1 / 62)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["d"] == pytest.approx(1 / 63)
    b = fused[0]
    assert b.score == pytest.approx(scores["b"])
    assert b.source == "hybrid"
    assert b.semantic_score == 0.8
    assert b.bm25_score == 5.0
    assert b.scores["semantic"] == 0.8
    assert b.scores["bm25"] == 5.0
    assert b.scores["rrf"] == pytest.approx(scores["b"])
    assert b.ranks["rrf"] == 1

    assert len(reciprocal_rank_fusion({"semantic": semantic, "bm25": bm25}, k=60, top_k=2)) == 2
    with pytest.raises(ValueError):
        reciprocal_rank_fusion({"x": semantic}, k=0)

    duplicate = _chunk("b", semantic=0.8)
    deduped = reciprocal_rank_fusion({"semantic": [duplicate, duplicate]}, k=60)
    assert len(deduped) == 1
    assert deduped[0].rrf_score == pytest.approx(1 / 61)


class _StubRetriever:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def retrieve(self, query, top_k=10, filters=None):
        self.calls.append({"query": query, "top_k": top_k, "filters": filters})
        return list(self.results)[:top_k]


def test_hybrid_retriever_runs_both_and_fuses() -> None:
    semantic = _StubRetriever([_chunk("a", semantic=0.9), _chunk("b", semantic=0.8)])
    bm25 = _StubRetriever([_chunk("b", bm25=3.0), _chunk("c", bm25=2.0)])
    hybrid = HybridRetriever(semantic, bm25, rrf_k=60)
    outcome = hybrid.retrieve("query", top_k=2, filters={"category": "x"}, semantic_top_k=5, bm25_top_k=7)
    assert [item.chunk_id for item in outcome.results] == ["b", "a"]
    assert outcome.semantic_count == 2
    assert outcome.bm25_count == 2
    assert outcome.fused_count == 2
    assert semantic.calls == [{"query": "query", "top_k": 5, "filters": {"category": "x"}}]
    assert bm25.calls == [{"query": "query", "top_k": 7, "filters": {"category": "x"}}]
    assert set(outcome.timings_ms) == {"semantic_ms", "bm25_ms", "fusion_ms"}


def _service(case_root, *, reranker_fail=False, reranker_enabled=True, score_threshold=0.0):
    settings = make_settings(
        case_root,
        reranker_enabled=reranker_enabled,
        retrieval_score_threshold=score_threshold,
        rrf_k=60,
    )
    provider = FakeEmbeddingProvider(16)
    embedding_service = EmbeddingService(provider, expected_dimension=16)
    store = InMemoryVectorStore()
    from app.vector_store.interfaces.vector_store import VectorRecord

    store.add_documents(
        [
            VectorRecord(
                id="c1",
                document="Pandas eat bamboo in mountain forests",
                embedding=provider._embed("Pandas eat bamboo in mountain forests"),
                metadata={"document_id": "d1", "category": "animals", "chunk_index": 0},
            ),
            VectorRecord(
                id="c2",
                document="Penguins swim in cold oceans",
                embedding=provider._embed("Penguins swim in cold oceans"),
                metadata={"document_id": "d1", "category": "animals", "chunk_index": 1},
            ),
            VectorRecord(
                id="c3",
                document="Quarterly revenue budget planning",
                embedding=provider._embed("Quarterly revenue budget planning"),
                metadata={"document_id": "d2", "category": "finance", "chunk_index": 0},
            ),
        ]
    )
    bm25 = JsonFileBM25Index(case_root / "bm25.json")
    bm25.add_documents(_bm25_docs())
    reranker = RerankerService(
        enabled=reranker_enabled,
        provider=FakeRerankerProvider(fail=reranker_fail) if reranker_enabled else None,
        top_k=5,
        fail_open=True,
    )
    return RetrievalService.from_settings(
        settings,
        embedding_service=embedding_service,
        vector_store=store,
        bm25_index=bm25,
        reranker_service=reranker,
    )


def test_retrieval_service_modes(case_root) -> None:
    service = _service(case_root)
    semantic = service.retrieve("pandas bamboo", mode="semantic", rerank=False)
    assert semantic.mode == "semantic"
    assert semantic.results[0].chunk_id == "c1"
    assert semantic.reranked is False
    assert set(semantic.counts) == {"semantic", "fused", "final"}
    assert semantic.counts["final"] >= 1
    assert "retrieval_ms" in semantic.timings_ms and "total_ms" in semantic.timings_ms

    keyword = service.retrieve("pandas bamboo", mode="bm25", rerank=False)
    assert keyword.mode == "bm25"
    assert keyword.results[0].chunk_id == "c1"
    assert keyword.counts["bm25"] >= 1

    hybrid = service.retrieve("pandas bamboo", mode="hybrid", rerank=False)
    assert hybrid.mode == "hybrid"
    assert hybrid.results[0].chunk_id == "c1"
    assert set(hybrid.counts) == {"semantic", "bm25", "fused", "final"}
    assert "semantic_ms" in hybrid.timings_ms

    reranked = service.retrieve("penguins oceans", mode="semantic", rerank=True, top_k=2)
    assert reranked.reranked is True
    assert reranked.rerank_model == "fake-reranker"
    assert reranked.results[0].chunk_id == "c2"
    assert reranked.results[0].rerank_score is not None
    assert reranked.results[0].ranks["rerank"] == 1
    assert "rerank_ms" in reranked.timings_ms

    filtered = service.retrieve("revenue", mode="semantic", filters={"category": "finance"}, rerank=False)
    assert [item.chunk_id for item in filtered.results] == ["c3"]


def test_retrieval_service_fail_open_and_disabled_reranker(case_root) -> None:
    failing = _service(case_root, reranker_fail=True)
    outcome = failing.retrieve("pandas", mode="semantic", rerank=True)
    assert outcome.reranked is False
    assert outcome.rerank_model == "fake-reranker"
    assert outcome.rerank_error is not None and "reranker_unavailable" in outcome.rerank_error
    assert outcome.results[0].chunk_id == "c1"

    disabled = _service(case_root, reranker_enabled=False)
    outcome = disabled.retrieve("pandas", mode="semantic")
    assert outcome.reranked is False
    assert outcome.rerank_model is None

    strict = RerankerService(
        enabled=True,
        provider=FakeRerankerProvider(fail=True),
        fail_open=False,
    )
    with pytest.raises(RerankError):
        strict.rerank("q", [_chunk("a", semantic=0.5)])


def test_retrieval_service_threshold_and_errors(case_root) -> None:
    service = _service(case_root, score_threshold=0.99)
    outcome = service.retrieve("penguins oceans", mode="semantic", rerank=False)
    assert outcome.results == []
    assert outcome.counts["final"] == 0

    with pytest.raises(RetrievalError) as exc_info:
        service.retrieve("   ")
    assert exc_info.value.code == "invalid_query"
    with pytest.raises(RetrievalError) as exc_info:
        service.retrieve("q", mode="magic")
    assert exc_info.value.code == "invalid_retrieval_mode"
    with pytest.raises(RetrievalError) as exc_info:
        service.retrieve("q", top_k=0)
    assert exc_info.value.code == "invalid_top_k"
    with pytest.raises(RetrievalError):
        service.retrieve("q", top_k=201)
