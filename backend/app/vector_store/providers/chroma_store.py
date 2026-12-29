"""ChromaDB persistent vector store provider."""

from __future__ import annotations

import math
import re
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.observability.logging.logger import get_logger
from app.utils.errors import ConfigurationError, VectorStoreError
from app.utils.serialization import scalar_metadata
from app.vector_store.interfaces.vector_store import (
    VectorRecord,
    VectorSearchResult,
    VectorStore,
    normalize_filters,
)

logger = get_logger(__name__)

_COLLECTION_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,510}[A-Za-z0-9]$")


class ChromaVectorStore(VectorStore):
    """Persistent local ChromaDB collection with explicit embeddings."""

    provider_name = "chroma"

    def __init__(
        self,
        persist_directory: Path,
        collection_name: str,
        embedding_model: str,
        embedding_dimension: int,
        *,
        client: Any | None = None,
    ) -> None:
        if not _COLLECTION_NAME_RE.match(collection_name):
            raise ConfigurationError(
                "CHROMA_COLLECTION_NAME must be 3-512 characters of letters, digits, '_' or '-' "
                "and start/end alphanumeric."
            )
        if embedding_dimension <= 0:
            raise ConfigurationError("Embedding dimension must be positive.")
        self.persist_directory = Path(persist_directory).resolve()
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self.embedding_model = embedding_model
        self.embedding_dimension = embedding_dimension
        self._client = client
        self._collection: Any | None = None
        self._lock = threading.RLock()

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings
            except Exception as exc:  # pragma: no cover - dependency is pinned
                raise VectorStoreError("chromadb is not installed or failed to import.") from exc
            try:
                self._client = chromadb.PersistentClient(
                    path=str(self.persist_directory),
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
            except Exception as exc:
                raise VectorStoreError(f"Failed to initialize ChromaDB: {type(exc).__name__}") from exc
        return self._client

    def _validate_embedding(self, embedding: Sequence[float]) -> list[float]:
        try:
            values = [float(value) for value in embedding]
        except Exception as exc:
            raise VectorStoreError("Embedding must be a sequence of numbers.", status_code=400) from exc
        if len(values) != self.embedding_dimension:
            raise VectorStoreError(
                f"Embedding dimension mismatch: expected {self.embedding_dimension}, got {len(values)}.",
                code="embedding_dimension_mismatch",
                status_code=400,
            )
        if any(not math.isfinite(value) for value in values):
            raise VectorStoreError("Embedding contains non-finite values.", status_code=400)
        return values

    def _validate_collection_metadata(self, collection: Any) -> None:
        metadata = dict(collection.metadata or {})
        stored_model = metadata.get("embedding_model")
        stored_dimension = metadata.get("embedding_dimension")
        if stored_model is not None and str(stored_model) != self.embedding_model:
            raise VectorStoreError(
                f"Collection '{self.collection_name}' was indexed with embedding model "
                f"'{stored_model}', but the configured model is '{self.embedding_model}'. "
                "Reindex into a new collection or restore the original model.",
                code="collection_embedding_mismatch",
                status_code=409,
            )
        if stored_dimension is not None and int(stored_dimension) != self.embedding_dimension:
            raise VectorStoreError(
                f"Collection '{self.collection_name}' was indexed with dimension "
                f"{stored_dimension}, but the configured dimension is {self.embedding_dimension}.",
                code="embedding_dimension_mismatch",
                status_code=409,
            )
        expected = {
            **metadata,
            "embedding_model": self.embedding_model,
            "embedding_dimension": int(self.embedding_dimension),
        }
        if expected != metadata:
            collection.modify(metadata=expected)

    def _ensure_collection(self) -> Any:
        if self._collection is not None:
            return self._collection
        with self._lock:
            if self._collection is not None:
                return self._collection
            client = self._get_client()
            try:
                collection = client.get_collection(name=self.collection_name)
                self._validate_collection_metadata(collection)
            except VectorStoreError:
                raise
            except Exception:
                try:
                    collection = client.get_or_create_collection(
                        name=self.collection_name,
                        embedding_function=None,
                        configuration={"hnsw": {"space": "cosine"}},
                        metadata={
                            "embedding_model": self.embedding_model,
                            "embedding_dimension": int(self.embedding_dimension),
                        },
                    )
                except Exception as exc:
                    raise VectorStoreError(
                        f"Failed to create Chroma collection '{self.collection_name}': {type(exc).__name__}"
                    ) from exc
                logger.info(
                    "vector_store.collection_created",
                    extra={
                        "provider": self.provider_name,
                        "collection": self.collection_name,
                        "embedding_model": self.embedding_model,
                        "embedding_dimension": self.embedding_dimension,
                    },
                )
            self._collection = collection
            return collection

    def collection_exists(self) -> bool:
        """Check whether the collection exists in ChromaDB."""
        client = self._get_client()
        try:
            client.get_collection(name=self.collection_name)
            return True
        except Exception:
            return False

    def create_collection(self, embedding_model: str, embedding_dimension: int) -> None:
        """Create or validate the Chroma collection and its embedding metadata."""
        if embedding_model != self.embedding_model or int(embedding_dimension) != self.embedding_dimension:
            raise VectorStoreError(
                "Collection creation parameters do not match the configured embedding model/dimension.",
                code="collection_embedding_mismatch",
                status_code=409,
            )
        self._ensure_collection()

    def add_documents(self, records: Sequence[VectorRecord]) -> None:
        """Upsert records in bounded batches."""
        if not records:
            return
        collection = self._ensure_collection()
        ids: list[str] = []
        documents: list[str] = []
        embeddings: list[list[float]] = []
        metadatas: list[dict[str, Any] | None] = []
        for record in records:
            ids.append(record.id)
            documents.append(record.document)
            embeddings.append(self._validate_embedding(record.embedding))
            cleaned = scalar_metadata(record.metadata)
            metadatas.append(cleaned if cleaned else None)
        batch_size = 500
        try:
            for start in range(0, len(ids), batch_size):
                end = start + batch_size
                collection.upsert(
                    ids=ids[start:end],
                    documents=documents[start:end],
                    embeddings=embeddings[start:end],
                    metadatas=metadatas[start:end],
                )
        except Exception as exc:
            raise VectorStoreError(f"Failed to store vectors in ChromaDB: {type(exc).__name__}") from exc
        logger.info(
            "vector_store.vectors_added",
            extra={
                "provider": self.provider_name,
                "collection": self.collection_name,
                "record_count": len(ids),
            },
        )

    @staticmethod
    def _to_chroma_where(filters: dict[str, Any] | None) -> dict[str, Any] | None:
        normalized = normalize_filters(filters)
        if not normalized:
            return None
        conditions: list[dict[str, Any]] = []
        for key, condition in normalized.items():
            if isinstance(condition, list):
                conditions.append({key: {"$in": condition}})
            else:
                conditions.append({key: condition})
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def search(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        """Run cosine similarity search with optional metadata filtering."""
        if top_k <= 0:
            return []
        embedding = self._validate_embedding(query_embedding)
        collection = self._ensure_collection()
        try:
            where = self._to_chroma_where(filters)
            total = int(collection.count())
            if total == 0:
                return []
            result = collection.query(
                query_embeddings=[embedding],
                n_results=min(top_k, total),
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except VectorStoreError:
            raise
        except ValueError as exc:
            raise VectorStoreError(f"Invalid vector search filter: {exc}", status_code=400) from exc
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB search failed: {type(exc).__name__}") from exc

        ids = (result.get("ids") or [[]])[0] or []
        documents = (result.get("documents") or [[]])[0] or []
        metadatas = (result.get("metadatas") or [[]])[0] or []
        distances = (result.get("distances") or [[]])[0] or []
        hits: list[VectorSearchResult] = []
        for index, chunk_id in enumerate(ids):
            document = documents[index] if index < len(documents) else ""
            metadata = metadatas[index] if index < len(metadatas) else {}
            distance = distances[index] if index < len(distances) else 1.0
            try:
                score = 1.0 - float(distance)
            except (TypeError, ValueError):
                score = 0.0
            hits.append(
                VectorSearchResult(
                    id=str(chunk_id),
                    document="" if document is None else str(document),
                    metadata=dict(metadata or {}),
                    score=score,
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

    def _matching_ids(
        self,
        collection: Any,
        *,
        ids: Sequence[str] | None,
        document_id: str | None,
        filters: dict[str, Any] | None,
    ) -> list[str]:
        if ids is not None:
            unique = list(dict.fromkeys(str(item) for item in ids))
            if not unique:
                return []
            result = collection.get(ids=unique, include=[])
            return [str(item) for item in (result.get("ids") or [])]
        conditions: list[dict[str, Any]] = []
        if document_id is not None:
            conditions.append({"document_id": document_id})
        where = self._to_chroma_where(filters)
        if where:
            conditions.append(where)
        if not conditions:
            raise VectorStoreError(
                "delete_documents requires ids, document_id, or filters.",
                status_code=400,
            )
        where_clause: dict[str, Any] = conditions[0] if len(conditions) == 1 else {"$and": conditions}
        result = collection.get(where=where_clause, include=[])
        return [str(item) for item in (result.get("ids") or [])]

    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict[str, Any] | None = None,
    ) -> int:
        """Delete records by ids, document id or metadata filters."""
        if ids is None and document_id is None and not filters:
            raise VectorStoreError(
                "delete_documents requires ids, document_id, or filters.",
                status_code=400,
            )
        collection = self._ensure_collection()
        try:
            matched = self._matching_ids(collection, ids=ids, document_id=document_id, filters=filters)
            if not matched:
                return 0
            collection.delete(ids=matched)
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB delete failed: {type(exc).__name__}") from exc
        logger.info(
            "vector_store.vectors_deleted",
            extra={"provider": self.provider_name, "collection": self.collection_name, "deleted": len(matched)},
        )
        return len(matched)

    def _records_from_get(self, result: dict[str, Any]) -> list[VectorRecord]:
        ids = result.get("ids") or []
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []
        embeddings = result.get("embeddings")
        records: list[VectorRecord] = []
        for index, chunk_id in enumerate(ids):
            document = documents[index] if index < len(documents) else ""
            metadata = metadatas[index] if index < len(metadatas) else {}
            embedding: list[float] = []
            if embeddings is not None and index < len(embeddings) and embeddings[index] is not None:
                try:
                    embedding = [float(value) for value in embeddings[index]]
                except Exception:
                    embedding = []
            records.append(
                VectorRecord(
                    id=str(chunk_id),
                    document="" if document is None else str(document),
                    metadata=dict(metadata or {}),
                    embedding=embedding,
                )
            )
        return records

    def get_document(self, chunk_id: str) -> VectorRecord | None:
        """Fetch a single record by id."""
        collection = self._ensure_collection()
        try:
            result = collection.get(ids=[chunk_id], include=["documents", "metadatas", "embeddings"])
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB get failed: {type(exc).__name__}") from exc
        records = self._records_from_get(result)
        return records[0] if records else None

    def get_documents(
        self,
        document_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[VectorRecord]:
        """List records with optional document filter and pagination."""
        collection = self._ensure_collection()
        where = {"document_id": document_id} if document_id is not None else None
        try:
            result = collection.get(
                where=where,
                include=["documents", "metadatas", "embeddings"],
            )
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB get failed: {type(exc).__name__}") from exc
        records = self._records_from_get(result)
        records.sort(key=lambda record: (int(record.metadata.get("chunk_index", 0)), record.id))
        if offset:
            records = records[offset:]
        if limit is not None:
            records = records[:limit]
        return records

    def health_check(self) -> bool:
        """Check that the Chroma client responds."""
        try:
            client = self._get_client()
            heartbeat = getattr(client, "heartbeat", None)
            if callable(heartbeat):
                heartbeat()
            return True
        except Exception:
            return False

    def count(self) -> int:
        """Return the number of records in the collection."""
        collection = self._ensure_collection()
        try:
            return int(collection.count())
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB count failed: {type(exc).__name__}") from exc

    def close(self) -> None:
        """Release the underlying persistent Chroma client."""
        with self._lock:
            client = self._client
            self._client = None
            self._collection = None
        close = getattr(client, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
