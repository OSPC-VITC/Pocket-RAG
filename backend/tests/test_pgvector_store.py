"""pgvector provider unit tests using a scripted fake psycopg connection."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.utils.errors import ConfigurationError, VectorStoreConnectionError, VectorStoreError
from app.vector_store.interfaces.vector_store import VectorRecord
from app.vector_store.providers.pgvector_store import PgVectorStore


class FakeCursor:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection
        self.rowcount = -1

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def execute(self, query: str, params: Any = None) -> None:
        self.connection.executed.append((query, params))
        response = self.connection.next_response(query)
        self.connection.last_row = response
        if query.strip().upper().startswith("DELETE"):
            self.rowcount = int(self.connection.delete_count)

    def executemany(self, query: str, rows: Any) -> None:
        self.connection.executed_many.append((query, list(rows)))

    def fetchone(self) -> Any:
        return self.connection.last_row

    def fetchall(self) -> Any:
        return self.connection.rows


class FakeConnection:
    def __init__(self, responses: dict[str, Any] | None = None) -> None:
        self.executed: list[tuple[str, Any]] = []
        self.executed_many: list[tuple[str, list[Any]]] = []
        self.responses = responses or {}
        self.last_row: Any = None
        self.rows: list[Any] = []
        self.delete_count = 0
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def next_response(self, query: str) -> Any:
        for key, value in self.responses.items():
            if key in query:
                return value
        return self.last_row

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        self.closed = True


def make_store(connection: FakeConnection, **overrides: Any) -> PgVectorStore:
    kwargs = {
        "host": "db.example.com",
        "port": 5432,
        "dbname": "postgres",
        "user": "postgres",
        "password": "secret",
        "collection_name": "docs",
        "embedding_model": "test-model",
        "embedding_dimension": 3,
        "connect_factory": lambda **_: connection,
    }
    kwargs.update(overrides)
    return PgVectorStore(**kwargs)


def test_constructor_validation() -> None:
    with pytest.raises(ConfigurationError):
        PgVectorStore(
            host="",
            port=5432,
            dbname="postgres",
            user="u",
            password="p",
            collection_name="docs",
            embedding_model="m",
            embedding_dimension=3,
        )
    with pytest.raises(ConfigurationError):
        make_store(FakeConnection(), collection_name="bad-name")
    with pytest.raises(ConfigurationError):
        make_store(FakeConnection(), collection_name="a" * 70)
    with pytest.raises(ConfigurationError):
        make_store(FakeConnection(), embedding_dimension=0)


def test_connection_failure_is_wrapped() -> None:
    def failing(**_: Any) -> Any:
        raise OSError("refused")

    store = make_store(FakeConnection(), connect_factory=failing)
    assert store.health_check() is False
    with pytest.raises(VectorStoreConnectionError):
        store.count()


def test_create_collection_and_mismatch() -> None:
    connection = FakeConnection({"SELECT embedding_model": None})
    store = make_store(connection)
    store.create_collection("test-model", 3)
    sql = "\n".join(query for query, _ in connection.executed)
    assert "CREATE TABLE IF NOT EXISTS rag_collections" in sql
    assert "CREATE TABLE IF NOT EXISTS docs_chunks" in sql
    assert "embedding vector(3) NOT NULL" in sql
    assert "USING hnsw (embedding vector_cosine_ops)" in sql
    assert "INSERT INTO rag_collections" in sql
    assert connection.committed is True
    assert connection.closed is True

    mismatch = FakeConnection({"SELECT embedding_model": ("other-model", 3)})
    with pytest.raises(VectorStoreError) as exc_info:
        make_store(mismatch).create_collection("test-model", 3)
    assert exc_info.value.code == "collection_embedding_mismatch"

    dim_mismatch = FakeConnection({"SELECT embedding_model": ("test-model", 9)})
    with pytest.raises(VectorStoreError):
        make_store(dim_mismatch).create_collection("test-model", 3)

    with pytest.raises(VectorStoreError):
        store.create_collection("different", 3)


def test_add_documents_uses_parameterized_upsert() -> None:
    connection = FakeConnection()
    store = make_store(connection)
    records = [
        VectorRecord(
            id="chunk-1",
            document="hello",
            embedding=[0.5, 0.5, 0.5],
            metadata={"document_id": "doc-1", "nested": {"drop": True}, "page": 2},
        ),
        VectorRecord(
            id="chunk-2",
            document="world",
            embedding=[0.1, 0.2, 0.3],
            metadata={"document_id": "doc-1"},
        ),
    ]
    store.add_documents(records)
    assert len(connection.executed_many) == 1
    query, rows = connection.executed_many[0]
    assert "ON CONFLICT (id) DO UPDATE" in query
    assert "VALUES (%s, %s, %s, %s::jsonb, %s::vector)" in query
    assert rows[0][0] == "chunk-1"
    assert rows[0][1] == "doc-1"
    assert rows[0][2] == "hello"
    metadata = json.loads(rows[0][3])
    assert "nested" not in metadata
    assert metadata["page"] == 2
    assert rows[0][4].startswith("[0.5,0.5,0.5")
    store.add_documents([])
    assert len(connection.executed_many) == 1

    with pytest.raises(VectorStoreError):
        store.add_documents([VectorRecord(id="bad", document="x", embedding=[1.0], metadata={})])


def test_search_builds_parameterized_query() -> None:
    row = ("chunk-1", "hello", json.dumps({"document_id": "doc-1"}), 0.91)
    connection = FakeConnection()
    connection.rows = [row]
    store = make_store(connection)
    hits = store.search(
        [1.0, 0.0, 0.0],
        top_k=3,
        filters={"category": "hr", "score": {"$gte": 2}, "tag": ["a", "b"]},
    )
    query, params = connection.executed[0]
    assert "WHERE" in query
    assert "embedding <=> %s::vector" in query
    assert query.index("WHERE") < query.index("ORDER BY")
    assert "(metadata ->> %s)::numeric >=" in query
    assert "(metadata -> %s)::text = %s" in query
    assert "(metadata -> %s)::text = ANY(%s::text[])" in query
    assert params[0] == "[1,0,0]"
    assert params[-2] == "[1,0,0]"
    assert params[-1] == 3
    assert len(hits) == 1
    assert hits[0].score == pytest.approx(0.91)
    assert hits[0].metadata == {"document_id": "doc-1"}
    assert store.search([1.0, 0.0, 0.0], top_k=0) == []

    with pytest.raises(VectorStoreError):
        store.search([1.0], top_k=1)
    with pytest.raises(VectorStoreError):
        store.search([1.0, 0.0, 0.0], top_k=1, filters={"bad key": 1})


def test_filter_sql_operators() -> None:
    store = make_store(FakeConnection())
    conditions, params = store._filter_sql(
        {"a": "x", "b": {"$ne": "y"}, "c": {"$in": [1, 2]}, "d": {"$lte": 5}, "e": {"$gt": 1}, "f": {"$lt": 9}}
    )
    joined = " ".join(conditions)
    assert "(metadata -> %s)::text = %s" in joined
    assert "(metadata -> %s)::text <> %s" in joined
    assert "= ANY(%s::text[])" in joined
    assert ")::numeric <= %s" in joined
    assert ")::numeric > %s" in joined
    assert ")::numeric < %s" in joined
    assert json.dumps("x") in params
    assert ["1", "2"] in params


def test_delete_get_and_count() -> None:
    connection = FakeConnection()
    connection.delete_count = 2
    store = make_store(connection)
    assert store.delete_documents(document_id="doc-1") == 2
    query, params = connection.executed[0]
    assert query.startswith("DELETE FROM docs_chunks WHERE document_id = %s")
    assert params == ["doc-1"]

    connection.delete_count = 1
    assert store.delete_documents(ids=["a", "a", "b"], filters={"category": "hr"}) == 1
    query, params = connection.executed[1]
    assert "id = ANY(%s) AND" in query
    assert params[0] == ["a", "b"]

    assert store.delete_documents(ids=[]) == 0
    with pytest.raises(VectorStoreError):
        store.delete_documents()

    connection.last_row = ("chunk-1", "hello", json.dumps({"document_id": "doc-1"}), "[1, 0, 0]")
    record = store.get_document("chunk-1")
    assert record is not None
    assert record.embedding == [1.0, 0.0, 0.0]

    connection.rows = [("chunk-1", "hello", json.dumps({"document_id": "doc-1"}), "[1, 0, 0]")]
    records = store.get_documents(document_id="doc-1", limit=5, offset=1)
    assert len(records) == 1
    query, params = connection.executed[-1]
    assert "WHERE document_id = %s" in query
    assert params == ["doc-1", 5, 1]

    connection.responses["SELECT COUNT"] = (4,)
    assert store.count() == 4


def test_collection_exists_and_health() -> None:
    connection = FakeConnection({"SELECT EXISTS": (True,)})
    store = make_store(connection)
    assert store.collection_exists() is True
    assert store.health_check() is True

    failing = FakeConnection({"SELECT 1": None})
    failing.cursor = lambda: (_ for _ in ()).throw(RuntimeError("down"))  # type: ignore[method-assign]
    assert make_store(failing).health_check() is False


def test_operations_rollback_and_wrap_errors() -> None:
    connection = FakeConnection()
    connection.cursor = lambda: (_ for _ in ()).throw(RuntimeError("cursor failed"))  # type: ignore[method-assign]
    store = make_store(connection)
    with pytest.raises(VectorStoreError):
        store.search([1.0, 0.0, 0.0], top_k=1)
    assert connection.rolled_back is True
    assert connection.closed is True
