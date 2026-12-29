"""BM25 retriever backed by a persistent index."""

from __future__ import annotations

from app.retrieval.bm25.bm25_index import BM25Index
from app.retrieval.models import RetrievedChunk


class BM25Retriever:
    """Query the persistent BM25 index."""

    def __init__(self, index: BM25Index) -> None:
        self.index = index

    def retrieve(self, query: str, top_k: int = 10, filters: dict | None = None) -> list[RetrievedChunk]:
        """Retrieve keyword-relevant chunks."""
        return self.index.search(query, top_k=top_k, filters=filters)
