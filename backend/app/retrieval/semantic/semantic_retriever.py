"""Dense semantic retriever."""

from __future__ import annotations

import time
from typing import Any

from app.embeddings.embedding_service import EmbeddingService
from app.observability.logging.logger import get_logger
from app.retrieval.models import RetrievedChunk
from app.vector_store.interfaces.vector_store import VectorStore

logger = get_logger(__name__)


class SemanticRetriever:
    """Embed a query and search a vector store through its interface."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        score_threshold: float = 0.0,
    ) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.score_threshold = score_threshold

    def retrieve(self, query: str, top_k: int = 10, filters: dict[str, Any] | None = None) -> list[RetrievedChunk]:
        """Retrieve the most semantically similar chunks."""
        started = time.perf_counter()
        embedding = self.embedding_service.embed_query(query)
        hits = self.vector_store.search(embedding, top_k=top_k, filters=filters)
        results: list[RetrievedChunk] = []
        for hit in hits:
            if hit.score < self.score_threshold:
                continue
            metadata = dict(hit.metadata)
            document_id = str(metadata.get("document_id") or "")
            results.append(
                RetrievedChunk(
                    chunk_id=hit.id,
                    document_id=document_id,
                    text=hit.document,
                    metadata=metadata,
                    score=hit.score,
                    source="semantic",
                    semantic_score=hit.score,
                    ranks={"semantic": len(results) + 1},
                    scores={"semantic": hit.score},
                )
            )
        logger.info(
            "retrieval.semantic_completed",
            extra={
                "top_k": top_k,
                "result_count": len(results),
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return results
