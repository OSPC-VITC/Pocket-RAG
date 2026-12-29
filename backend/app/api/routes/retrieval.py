"""Retrieval endpoint (semantic, BM25 or hybrid with optional reranking)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.schemas.retrieval import RetrieveRequest
from app.dependencies import AppContainer, get_container
from app.retrieval.models import RetrievalOutcome

router = APIRouter(tags=["retrieval"])


@router.post("/retrieve", response_model=RetrievalOutcome, summary="Retrieve relevant chunks")
def retrieve(
    request: RetrieveRequest,
    container: AppContainer = Depends(get_container),
) -> RetrievalOutcome:
    """Retrieve ranked chunks without calling an LLM."""
    return container.retrieval_service.retrieve(
        request.query,
        mode=request.mode,
        top_k=request.top_k,
        filters=request.filters,
        rerank=request.rerank,
    )
