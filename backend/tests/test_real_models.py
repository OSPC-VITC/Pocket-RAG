"""Opt-in integration tests against real models and a live pgvector database.

Run with:
    RUN_MODEL_TESTS=1 ../.venv/Scripts/python.exe -m pytest -q -m requires_model tests/test_real_models.py
    RUN_POSTGRES_TESTS=1 ../.venv/Scripts/python.exe -m pytest -q -m requires_postgres tests/test_real_models.py

These tests download model weights on first use when RUN_MODEL_TESTS is enabled.
"""

from __future__ import annotations

import math
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.dependencies import AppContainer
from app.vector_store.interfaces.vector_store import VectorRecord
from app.vector_store.providers.pgvector_store import PgVectorStore
from tests.helpers import FakeLLMProvider, make_settings


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


@pytest.mark.requires_model
def test_real_embedding_reranker_chroma_ingest_retrieve_chat() -> None:
    """Exercise Sentence Transformers, CrossEncoder, Chroma and pipeline together."""
    root = Path(tempfile.mkdtemp(prefix="pocket-rag-real-models-"))
    container: AppContainer | None = None
    try:
        settings = make_settings(
            root,
            app_name="Pocket-RAG-RealModels-Test",
            app_env="testing",
            embedding_provider="sentence_transformers",
            embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            embedding_dimension=384,
            embedding_device="cpu",
            reranker_enabled=True,
            reranker_model="cross-encoder/ms-marco-MiniLM-L-6-v2",
            reranker_device="cpu",
            vector_store_provider="chroma",
            chroma_collection_name="pocket_rag_real_model_test",
            retrieval_score_threshold=0.0,
        )
        llm = FakeLLMProvider()
        container = AppContainer.build(settings, llm_provider=llm)

        docs = [
            (
                "leave.txt",
                "Employees receive twenty days of paid annual leave. Leave requests are approved by managers.",
            ),
            (
                "expenses.txt",
                "Travel expenses are reimbursed within thirty days after submitting receipts to finance.",
            ),
            (
                "security.txt",
                "Company laptops must use full disk encryption and multi-factor authentication.",
            ),
        ]
        for filename, text in docs:
            result = container.ingestion_pipeline.ingest(text.encode("utf-8"), filename)
            assert result.status == "ingested"
            assert result.chunk_count >= 1

        health = container.vector_store.health_check()
        assert health is True
        assert container.vector_store.count() >= 3

        embedding = container.embedding_provider.embed_query("annual leave policy")
        assert len(embedding) == 384
        assert math.isclose(math.sqrt(sum(value * value for value in embedding)), 1.0, rel_tol=1e-4)

        semantic = container.retrieval_service.retrieve("How many annual leave days do employees get?", mode="semantic", top_k=3)
        assert semantic.results
        assert semantic.results[0].metadata["source_filename"] == "leave.txt"

        hybrid = container.retrieval_service.retrieve(
            "laptop encryption and authentication",
            mode="hybrid",
            top_k=3,
            rerank=True,
        )
        assert hybrid.reranked is True
        assert hybrid.results
        assert hybrid.results[0].metadata["source_filename"] == "security.txt"
        assert hybrid.results[0].rerank_score is not None

        chat = container.rag_pipeline.chat("How many days of annual leave are provided?")
        assert chat.insufficient_context is False
        assert chat.grounded is True
        assert chat.citations
        assert chat.citations[0].filename == "leave.txt"
        assert len(llm.calls) == 1

        # Verify real Chroma persistence across a reopened container.
        container.close()
        container = None
        reopened = AppContainer.build(settings, llm_provider=FakeLLMProvider())
        try:
            assert reopened.vector_store.count() >= 3
            persisted = reopened.retrieval_service.retrieve("travel expense reimbursement", mode="semantic", top_k=2)
            assert persisted.results
            assert persisted.results[0].metadata["source_filename"] == "expenses.txt"
        finally:
            reopened.close()
    finally:
        if container is not None:
            container.close()
        # Chroma on Windows may keep file handles; best-effort cleanup.
        shutil.rmtree(root, ignore_errors=True)


@pytest.mark.requires_postgres
def test_pgvector_live_crud_filters_and_cleanup() -> None:
    """Exercise the pgvector provider against a live PostgreSQL+pgvector database."""
    host = os.environ.get("SUPABASE_DB_HOST", "")
    user = os.environ.get("SUPABASE_DB_USER", "")
    password = os.environ.get("SUPABASE_DB_PASSWORD", "")
    if not (host and user and password):
        pytest.skip("SUPABASE_DB_HOST, SUPABASE_DB_USER and SUPABASE_DB_PASSWORD are required for live pgvector tests")

    try:
        import psycopg
    except Exception as exc:  # pragma: no cover - dependency is pinned
        pytest.skip(f"psycopg is not available: {exc}")

    port = int(os.environ.get("SUPABASE_DB_PORT", "5432"))
    dbname = os.environ.get("SUPABASE_DB_NAME", "postgres")
    connect_kwargs: dict[str, Any] = {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": user,
        "password": password,
        "connect_timeout": 10,
    }

    try:
        with psycopg.connect(**connect_kwargs) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
                if cursor.fetchone() is None:
                    pytest.skip("pgvector extension is not enabled on the target database")
    except Exception as exc:
        pytest.skip(f"PostgreSQL is not reachable: {type(exc).__name__}")

    suffix = uuid.uuid4().hex[:8]
    collection = f"pocket_rag_test_{suffix}"
    store = PgVectorStore(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        collection_name=collection,
        embedding_model="test-embedding",
        embedding_dimension=4,
    )

    def _unit(index: int) -> list[float]:
        vector = [0.0, 0.0, 0.0, 0.0]
        vector[index] = 1.0
        return vector

    records = [
        VectorRecord(
            id="chunk-a",
            document="Annual leave policy document",
            metadata={"document_id": "doc-1", "chunk_index": 0, "category": "hr", "source_filename": "hr.txt"},
            embedding=_unit(0),
        ),
        VectorRecord(
            id="chunk-b",
            document="Travel expense reimbursement document",
            metadata={
                "document_id": "doc-1",
                "chunk_index": 1,
                "category": "finance",
                "source_filename": "finance.txt",
                "score_value": 7,
            },
            embedding=_unit(1),
        ),
        VectorRecord(
            id="chunk-c",
            document="Laptop encryption and security document",
            metadata={"document_id": "doc-2", "chunk_index": 0, "category": "security", "source_filename": "sec.txt"},
            embedding=_unit(2),
        ),
    ]

    try:
        assert store.health_check() is True
        store.create_collection("test-embedding", 4)
        assert store.collection_exists() is True
        store.add_documents(records)
        assert store.count() == 3

        fetched = store.get_document("chunk-b")
        assert fetched is not None
        assert fetched.document.startswith("Travel")
        assert fetched.embedding == pytest.approx(_unit(1), abs=1e-5)

        listed = store.get_documents(document_id="doc-1")
        assert [record.id for record in listed] == ["chunk-a", "chunk-b"]

        hits = store.search(_unit(1), top_k=2)
        assert [hit.id for hit in hits][:1] == ["chunk-b"]
        assert hits[0].score == pytest.approx(1.0, abs=1e-4)

        filtered = store.search(_unit(0), top_k=5, filters={"category": "finance"})
        assert [hit.id for hit in filtered] == ["chunk-b"]

        op_filtered = store.search(_unit(2), top_k=5, filters={"score_value": {"$gte": 5}})
        assert [hit.id for hit in op_filtered] == ["chunk-b"]

        assert store.delete_documents(ids=["chunk-a"]) == 1
        assert store.delete_documents(document_id="doc-2") == 1
        assert store.count() == 1
    finally:
        try:
            with psycopg.connect(**connect_kwargs) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(f"DROP TABLE IF EXISTS {store._table}")
                    cursor.execute("DELETE FROM rag_collections WHERE name = %s", (collection,))
        except Exception:
            pass


@pytest.mark.requires_model
def test_real_embedding_similarity_sanity() -> None:
    """Verify the real embedding model gives related sentences higher cosine similarity."""
    from app.embeddings.providers.sentence_transformer import SentenceTransformerEmbeddingProvider

    provider = SentenceTransformerEmbeddingProvider(
        "sentence-transformers/all-MiniLM-L6-v2",
        dimension=384,
        device="cpu",
        batch_size=4,
    )
    query = provider.embed_query("paid vacation days for employees")
    vectors = provider.embed_documents(
        [
            "Employees receive twenty days of paid annual leave.",
            "The database migration runs on Tuesday night.",
        ]
    )
    related = _cosine_similarity(query, vectors[0])
    unrelated = _cosine_similarity(query, vectors[1])
    assert len(query) == 384
    assert related > unrelated
