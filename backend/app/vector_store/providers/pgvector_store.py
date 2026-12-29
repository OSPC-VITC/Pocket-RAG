"""Supabase PostgreSQL + pgvector storage provider."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from app.observability.logging.logger import get_logger
from app.utils.errors import (
    ConfigurationError,
    VectorStoreConnectionError,
    VectorStoreDimensionError,
    VectorStoreError,
)
from app.utils.serialization import scalar_metadata, to_jsonable
from app.vector_store.interfaces.vector_store import (
    VectorRecord,
    VectorSearchResult,
    VectorStore,
    normalize_filters,
)

logger = get_logger(__name__)

_COLLECTION_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,50}$")


class PgVectorStore(VectorStore):
    """PostgreSQL pgvector provider with parameterized SQL and metadata filters."""

    provider_name = "pgvector"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        dbname: str,
        user: str,
        password: str,
        collection_name: str,
        embedding_model: str,
        embedding_dimension: int,
        connect_timeout: int = 5,
        connect_factory: Callable[..., Any] | None = None,
    ) -> None:
        if not host or not user or not password:
            raise ConfigurationError(
                "PgVectorStore requires SUPABASE_DB_HOST, SUPABASE_DB_USER and SUPABASE_DB_PASSWORD."
            )
        if not _COLLECTION_NAME_RE.match(collection_name):
            raise ConfigurationError(
                "PGVECTOR_COLLECTION_NAME must start with a letter/underscore and contain only letters, digits or underscores."
            )
        if embedding_dimension <= 0:
            raise ConfigurationError("Embedding dimension must be positive.")
        self._host = host
        self._port = int(port)
        self._dbname = dbname
        self._user = user
        self._password = password
        self._connect_timeout = connect_timeout
        self._connect_factory = connect_factory
        self.collection_name = collection_name
        self.embedding_model = embedding_model
        self.embedding_dimension = embedding_dimension
        self._table = f"{collection_name}_chunks"
        if len(self._table) > 63:
            raise ConfigurationError("PGVECTOR_COLLECTION_NAME is too long for PostgreSQL identifiers.")

    def _connect(self) -> Any:
        try:
            if self._connect_factory is not None:
                return self._connect_factory(
                    host=self._host,
                    port=self._port,
                    dbname=self._dbname,
                    user=self._user,
                    password=self._password,
                    connect_timeout=self._connect_timeout,
                )
            import psycopg

            return psycopg.connect(
                host=self._host,
                port=self._port,
                dbname=self._dbname,
                user=self._user,
                password=self._password,
                connect_timeout=self._connect_timeout,
            )
        except VectorStoreConnectionError:
            raise
        except Exception as exc:
            raise VectorStoreConnectionError(
                "Could not connect to PostgreSQL for pgvector storage. Check Supabase database settings."
            ) from exc

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        connection = self._connect()
        try:
            yield connection
            commit = getattr(connection, "commit", None)
            if callable(commit):
                commit()
        except VectorStoreError:
            self._rollback(connection)
            raise
        except Exception as exc:
            self._rollback(connection)
            raise VectorStoreError(f"pgvector operation failed: {type(exc).__name__}") from exc
        finally:
            close = getattr(connection, "close", None)
            if callable(close):
                close()

    @staticmethod
    def _rollback(connection: Any) -> None:
        rollback = getattr(connection, "rollback", None)
        if callable(rollback):
            try:
                rollback()
            except Exception:
                pass

    def _validate_embedding(self, embedding: Sequence[float]) -> list[float]:
        try:
            values = [float(value) for value in embedding]
        except Exception as exc:
            raise VectorStoreError("Embedding must be a sequence of numbers.", status_code=400) from exc
        if len(values) != self.embedding_dimension:
            raise VectorStoreDimensionError(
                f"Embedding dimension mismatch: expected {self.embedding_dimension}, got {len(values)}."
            )
        if any(not math.isfinite(value) for value in values):
            raise VectorStoreError("Embedding contains non-finite values.", status_code=400)
        return values

    @staticmethod
    def _vector_literal(values: Sequence[float]) -> str:
        return "[" + ",".join(f"{float(value):.8g}" for value in values) + "]"

    def _filter_sql(self, filters: dict[str, Any] | None) -> tuple[list[str], list[Any]]:
        try:
            normalized = normalize_filters(filters)
        except ValueError as exc:
            raise VectorStoreError(f"Invalid metadata filter: {exc}", status_code=400) from exc
        conditions: list[str] = []
        params: list[Any] = []
        if not normalized:
            return conditions, params
        for key, condition in normalized.items():
            if isinstance(condition, list):
                conditions.append("(metadata -> %s)::text = ANY(%s::text[])")
                params.extend([key, [json.dumps(item) for item in condition]])
            elif isinstance(condition, dict):
                for operator, operand in condition.items():
                    if operator == "$ne":
                        conditions.append("(metadata -> %s)::text <> %s")
                        params.extend([key, json.dumps(operand)])
                    elif operator == "$in":
                        conditions.append("(metadata -> %s)::text = ANY(%s::text[])")
                        params.extend([key, [json.dumps(item) for item in operand]])
                    else:
                        sql_operator = {"$gte": ">=", "$lte": "<=", "$gt": ">", "$lt": "<"}[operator]
                        conditions.append(f"(metadata ->> %s)::numeric {sql_operator} %s")
                        params.extend([key, float(operand)])
            else:
                conditions.append("(metadata -> %s)::text = %s")
                params.extend([key, json.dumps(condition)])
        return conditions, params

    def collection_exists(self) -> bool:
        """Check whether the chunk table exists."""
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT EXISTS (SELECT FROM information_schema.tables "
                    "WHERE table_schema = current_schema() AND table_name = %s)",
                    (self._table,),
                )
                row = cursor.fetchone()
        return bool(row and row[0])

    def create_collection(self, embedding_model: str, embedding_dimension: int) -> None:
        """Create the collection registry row and chunk table, validating metadata."""
        if embedding_model != self.embedding_model or int(embedding_dimension) != self.embedding_dimension:
            raise VectorStoreError(
                "Collection creation parameters do not match the configured embedding model/dimension.",
                code="collection_embedding_mismatch",
                status_code=409,
            )
        dimension = int(embedding_dimension)
        index_doc = f"idx_{self._table[:40]}_document_id"
        index_vec = f"idx_{self._table[:44]}_embedding_hnsw"
        try:
            with self._connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS rag_collections (
                            name TEXT PRIMARY KEY,
                            embedding_model TEXT NOT NULL,
                            embedding_dimension INTEGER NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                    cursor.execute(
                        "SELECT embedding_model, embedding_dimension FROM rag_collections WHERE name = %s",
                        (self.collection_name,),
                    )
                    row = cursor.fetchone()
                    if row:
                        stored_model = str(row[0])
                        stored_dimension = int(row[1])
                        if stored_model != embedding_model:
                            raise VectorStoreError(
                                f"Collection '{self.collection_name}' was indexed with embedding model "
                                f"'{stored_model}', but the configured model is '{embedding_model}'.",
                                code="collection_embedding_mismatch",
                                status_code=409,
                            )
                        if stored_dimension != dimension:
                            raise VectorStoreDimensionError(
                                f"Collection '{self.collection_name}' was indexed with dimension "
                                f"{stored_dimension}, but the configured dimension is {dimension}.",
                            )
                    else:
                        cursor.execute(
                            "INSERT INTO rag_collections (name, embedding_model, embedding_dimension) "
                            "VALUES (%s, %s, %s)",
                            (self.collection_name, embedding_model, dimension),
                        )
                    cursor.execute(
                        f"""
                        CREATE TABLE IF NOT EXISTS {self._table} (
                            id TEXT PRIMARY KEY,
                            document_id TEXT NOT NULL,
                            document TEXT NOT NULL,
                            metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                            embedding vector({dimension}) NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                    cursor.execute(
                        f"CREATE INDEX IF NOT EXISTS {index_doc} ON {self._table} (document_id)"
                    )
                    cursor.execute(
                        f"CREATE INDEX IF NOT EXISTS {index_vec} ON {self._table} "
                        "USING hnsw (embedding vector_cosine_ops)"
                    )
        except VectorStoreError:
            raise
        except VectorStoreConnectionError:
            raise
        except Exception as exc:
            raise VectorStoreError(
                "Failed to initialize pgvector schema. Run the SQL migration in "
                "backend/migrations/pgvector and verify the vector extension is enabled. "
                f"({type(exc).__name__})"
            ) from exc

    def add_documents(self, records: Sequence[VectorRecord]) -> None:
        """Upsert records with validated vectors and parameterized SQL."""
        if not records:
            return
        rows: list[tuple[str, str, str, str, str]] = []
        for record in records:
            embedding = self._validate_embedding(record.embedding)
            metadata = scalar_metadata(record.metadata)
            document_id = str(record.metadata.get("document_id", ""))
            rows.append(
                (
                    record.id,
                    document_id,
                    record.document,
                    json.dumps(to_jsonable(metadata), ensure_ascii=False),
                    self._vector_literal(embedding),
                )
            )
        try:
            with self._connection() as connection:
                with connection.cursor() as cursor:
                    cursor.executemany(
                        f"""
                        INSERT INTO {self._table} (id, document_id, document, metadata, embedding)
                        VALUES (%s, %s, %s, %s::jsonb, %s::vector)
                        ON CONFLICT (id) DO UPDATE SET
                            document_id = EXCLUDED.document_id,
                            document = EXCLUDED.document,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                        """,
                        rows,
                    )
        except VectorStoreError:
            raise
        logger.info(
            "vector_store.vectors_added",
            extra={
                "provider": self.provider_name,
                "collection": self.collection_name,
                "record_count": len(rows),
            },
        )

    def search(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        """Cosine similarity search using pgvector's ``<=>`` operator."""
        if top_k <= 0:
            return []
        embedding = self._validate_embedding(query_embedding)
        conditions, filter_params = self._filter_sql(filters)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        vector_literal = self._vector_literal(embedding)
        query = (
            f"SELECT id, document, metadata::text, (1 - (embedding <=> %s::vector)) AS score "
            f"FROM {self._table} {where_clause} "
            "ORDER BY embedding <=> %s::vector LIMIT %s"
        )
        params: list[Any] = [vector_literal, *filter_params, vector_literal, int(top_k)]
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()
        hits: list[VectorSearchResult] = []
        for row in rows or []:
            metadata = json.loads(row[2]) if isinstance(row[2], str) else dict(row[2] or {})
            hits.append(
                VectorSearchResult(
                    id=str(row[0]),
                    document=str(row[1]),
                    metadata=metadata,
                    score=float(row[3]),
                )
            )
        logger.info(
            "vector_store.search_completed",
            extra={
                "provider": self.provider_name,
                "collection": self.collection_name,
                "top_k": top_k,
                "result_count": len(hits),
            },
        )
        return hits

    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict[str, Any] | None = None,
    ) -> int:
        """Delete matching records with parameterized selectors."""
        conditions: list[str] = []
        params: list[Any] = []
        if ids is not None:
            unique_ids = list(dict.fromkeys(str(item) for item in ids))
            if not unique_ids:
                return 0
            conditions.append("id = ANY(%s)")
            params.append(unique_ids)
        if document_id is not None:
            conditions.append("document_id = %s")
            params.append(document_id)
        filter_conditions, filter_params = self._filter_sql(filters)
        conditions.extend(filter_conditions)
        params.extend(filter_params)
        if not conditions:
            raise VectorStoreError(
                "delete_documents requires ids, document_id, or filters.",
                status_code=400,
            )
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(f"DELETE FROM {self._table} WHERE {' AND '.join(conditions)}", params)
                deleted = int(cursor.rowcount if cursor.rowcount is not None and cursor.rowcount >= 0 else 0)
        logger.info(
            "vector_store.vectors_deleted",
            extra={"provider": self.provider_name, "collection": self.collection_name, "deleted": deleted},
        )
        return deleted

    def _row_to_record(self, row: Sequence[Any]) -> VectorRecord:
        metadata = json.loads(row[2]) if isinstance(row[2], str) else dict(row[2] or {})
        try:
            embedding = [float(value) for value in json.loads(row[3] or "[]")]
        except (TypeError, ValueError, json.JSONDecodeError):
            embedding = []
        return VectorRecord(
            id=str(row[0]),
            document=str(row[1]),
            metadata=metadata,
            embedding=embedding,
        )

    def get_document(self, chunk_id: str) -> VectorRecord | None:
        """Fetch one record by its chunk id."""
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT id, document, metadata::text, embedding::text FROM {self._table} WHERE id = %s",
                    (chunk_id,),
                )
                row = cursor.fetchone()
        return self._row_to_record(row) if row else None

    def get_documents(
        self,
        document_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[VectorRecord]:
        """List records, optionally for one document, with pagination."""
        where_clause = "WHERE document_id = %s" if document_id is not None else ""
        params: list[Any] = [document_id] if document_id is not None else []
        query = (
            f"SELECT id, document, metadata::text, embedding::text FROM {self._table} {where_clause} "
            "ORDER BY COALESCE((metadata ->> 'chunk_index')::int, 0), id LIMIT %s OFFSET %s"
        )
        params.extend([limit, int(offset)])
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall() or []
        return [self._row_to_record(row) for row in rows]

    def health_check(self) -> bool:
        """Return True when a simple query succeeds."""
        try:
            with self._connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
            return True
        except Exception:
            return False

    def count(self) -> int:
        """Return the number of stored records."""
        with self._connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(f"SELECT COUNT(*) FROM {self._table}")
                row = cursor.fetchone()
        return int(row[0]) if row else 0
