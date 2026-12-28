"""Stateless RAG chat endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.schemas.retrieval import ChatRequest
from app.dependencies import AppContainer, get_container
from app.pipeline.models import ChatResult

router = APIRouter(tags=["chat"])


@router.post(
    "/chat",
    response_model=ChatResult,
    summary="Answer a question with grounded citations",
    responses={
        400: {"description": "Guardrail blocked the query or retrieval input was invalid"},
        429: {"description": "LLM provider rate limit exhausted"},
        502: {"description": "LLM provider error"},
        503: {"description": "Missing configuration (for example GROQ_API_KEY) or dependency outage"},
    },
)
def chat(
    request: ChatRequest,
    container: AppContainer = Depends(get_container),
) -> ChatResult:
    """Run guardrails, retrieval, context budgeting, grounded generation and output validation.

    The service is stateless: no conversation history is stored between requests.
    """
    return container.rag_pipeline.chat(
        request.query,
        mode=request.mode,
        top_k=request.top_k,
        filters=request.filters,
        rerank=request.rerank,
        max_context_tokens=request.max_context_tokens,
    )
