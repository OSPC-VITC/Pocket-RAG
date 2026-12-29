"""ChromaDB vector store integration tests."""

from __future__ import annotations

import pytest

from app.utils.errors import ConfigurationError, VectorStoreError
from app.vector_store.interfaces.vector_store import VectorRecord, normalize_filters
from app.vector_store.providers.chroma_store import ChromaVectorStore


@pytest.fixture
def chroma(case_root):
    store = ChromaVectorStore(
        persist_directory=case_root / "chroma",
        collection_name="test_collection",
        embedding_model="test-model",
        embedding_dimension=4,
    )
    yield store
    close = getattr(store._client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _records() -> list[VectorRecord]:
    return [
        VectorRecord(
            id="a",
            document="alpha document",
            embedding=[1.0, 0.0, 0.0, 0.0],
            metadata={"document_id": "doc1", "category": "animals", "chunk_index": 0},
        ),
        VectorRecord(
            id="b",
            document="beta document",
            embedding=[0.9, 0.1, 0.0, 0.0],
            metadata={"document_id": "doc1", "category": "animals", "chunk_index": 1},
        ),
        VectorRecord(
            id="c",
            document="gamma document",
            embedding=[0.0, 1.0, 0.0, 0.0],
            metadata={"document_id": "doc2", "category": "finance", "chunk_index": 0},
        ),
    ]


def test_collection_lifecycle(chroma: ChromaVectorStore) -> None:
    assert chroma.collection_exists() is False
    chroma.ensure_collection()
    assert chroma.collection_exists() is True
    assert chroma.health_check() is True
    assert chroma.count() == 0
    chroma.add_documents(_records())
    assert chroma.count() == 3
    chroma.add_documents([_records()[0].model_copy(update={"document": "alpha updated"})])
    assert chroma.count() == 3
    assert chroma.get_document("a").document == "alpha updated"
    assert chroma.get_document("missing") is None


def test_search_scores_and_filters(chroma: ChromaVectorStore) -> None:
    chroma.add_documents(_records())
    hits = chroma.search([1.0, 0.0, 0.0, 0.0], top_k=2)
    assert [hit.id for hit in hits] == ["a", "b"]
    assert hits[0].score == pytest.approx(1.0, abs=1e-5)
    assert hits[0].metadata["category"] == "animals"

    filtered = chroma.search([1.0, 0.0, 0.0, 0.0], top_k=5, filters={"category": "finance"})
    assert [hit.id for hit in filtered] == ["c"]

    in_filter = chroma.search(
        [1.0, 0.0, 0.0, 0.0], top_k=5, filters={"document_id": {"$in": ["doc2"]}}
    )
    assert [hit.id for hit in in_filter] == ["c"]

    ne_filter = chroma.search(
        [1.0, 0.0, 0.0, 0.0], top_k=5, filters={"category": {"$ne": "finance"}, "document_id": "doc1"}
    )
    assert [hit.id for hit in ne_filter] == ["a", "b"]

    assert chroma.search([1.0, 0.0, 0.0, 0.0], top_k=0) == []


def test_get_documents_and_delete(chroma: ChromaVectorStore) -> None:
    chroma.add_documents(_records())
    doc1 = chroma.get_documents(document_id="doc1")
    assert [record.id for record in doc1] == ["a", "b"]
    assert chroma.get_documents(limit=1, offset=1)[0].id == "c"

    assert chroma.delete_documents(ids=["a", "missing"]) == 1
    assert chroma.delete_documents(filters={"category": "finance"}) == 1
    assert chroma.count() == 1
    assert chroma.delete_documents(document_id="doc1") == 1
    assert chroma.count() == 0
    with pytest.raises(VectorStoreError):
        chroma.delete_documents()
    assert chroma.delete_documents(ids=[]) == 0


def test_validation_errors(chroma: ChromaVectorStore, case_root) -> None:
    with pytest.raises(VectorStoreError) as exc_info:
        chroma.search([1.0, 2.0], top_k=1)
    assert exc_info.value.status_code == 400
    with pytest.raises(VectorStoreError):
        chroma.add_documents(
            [VectorRecord(id="x", document="x", embedding=[1.0], metadata={})]
        )
    with pytest.raises(VectorStoreError):
        chroma.search([float("nan")] * 4, top_k=1)
    with pytest.raises(VectorStoreError):
        chroma.search([1.0] * 4, top_k=1, filters={"bad key": "x"})
    with pytest.raises(ConfigurationError):
        ChromaVectorStore(
            case_root / "other",
            collection_name="x",
            embedding_model="m",
            embedding_dimension=4,
        )
    with pytest.raises(ConfigurationError):
        ChromaVectorStore(
            case_root / "other", collection_name="valid", embedding_model="m", embedding_dimension=0
        )


def test_collection_embedding_mismatch_is_detected(case_root) -> None:
    path = case_root / "chroma-mismatch"
    first = ChromaVectorStore(path, "shared", "model-a", 4)
    first.ensure_collection()
    second = ChromaVectorStore(path, "shared", "model-b", 4)
    with pytest.raises(VectorStoreError) as exc_info:
        second.ensure_collection()
    assert exc_info.value.code == "collection_embedding_mismatch"
    assert exc_info.value.status_code == 409

    third = ChromaVectorStore(path, "shared", "model-a", 8)
    with pytest.raises(VectorStoreError) as dim_exc:
        third.ensure_collection()
    assert dim_exc.value.code == "embedding_dimension_mismatch"


def test_persistent_across_instances(case_root) -> None:
    path = case_root / "chroma-persist"
    first = ChromaVectorStore(path, "persist", "model-a", 4)
    first.add_documents(_records())
    second = ChromaVectorStore(path, "persist", "model-a", 4)
    assert second.count() == 3
    assert second.collection_exists() is True
    hits = second.search([0.0, 1.0, 0.0, 0.0], top_k=1)
    assert hits[0].id == "c"


def test_normalize_filters() -> None:
    assert normalize_filters(None) is None
    assert normalize_filters({}) is None
    assert normalize_filters({"a": 1, "b": ["x", "y"], "c": {"$gte": 2}}) == {
        "a": 1,
        "b": ["x", "y"],
        "c": {"$gte": 2},
    }
    invalid = [
        "not a dict",
        {"bad key!": 1},
        {"a": []},
        {"a": {"$exists": True}},
        {"a": {"$in": []}},
        {"a": {"$gte": "x"}},
        {"a": {"$ne": ["not", "scalar"]}},
        {"a": {"nested": {"bad": 1}}},
        {"a": object()},
    ]
    for value in invalid:
        with pytest.raises(ValueError):
            normalize_filters(value)  # type: ignore[arg-type]
