"""Liveness and readiness endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Response

from app import __version__
from app.api.schemas.health import ComponentCheck, HealthResponse, ReadinessResponse
from app.dependencies import AppContainer, get_container

router = APIRouter(tags=["health"])


def _safe_check(check: Callable[[], Any]) -> bool:
    try:
        return bool(check())
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health(container: AppContainer = Depends(get_container)) -> HealthResponse:
    """Return 200 when the process is alive."""
    return HealthResponse(service=container.settings.app_name, version=__version__)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness check",
    responses={503: {"model": ReadinessResponse, "description": "A required dependency is unavailable"}},
)
def readiness(
    response: Response,
    container: AppContainer = Depends(get_container),
) -> ReadinessResponse:
    """Verify storage, lexical index, embeddings configuration and vector store health."""
    settings = container.settings

    vector_ok = _safe_check(container.vector_store.health_check)
    collection_ok = _safe_check(container.vector_store.collection_exists)
    bm25_ok = _safe_check(container.bm25_index.health_check)
    metadata_ok = _safe_check(container.metadata_storage.health_check)
    llm_ok = bool(container.llm_configured)

    try:
        vector_count: int | None = int(container.vector_store.count()) if vector_ok else None
    except Exception:
        vector_count = None

    checks: dict[str, ComponentCheck] = {
        "vector_store": ComponentCheck(
            ok=bool(vector_ok and collection_ok),
            required=True,
            details={
                "provider": container.vector_store.provider_name,
                "collection": container.vector_store.collection_name,
                "healthy": bool(vector_ok),
                "collection_initialized": bool(collection_ok),
                "record_count": vector_count,
            },
        ),
        "metadata_storage": ComponentCheck(
            ok=bool(metadata_ok),
            required=True,
            details={"backend": "sqlite"},
        ),
        "bm25_index": ComponentCheck(
            ok=bool(bm25_ok),
            required=True,
            details={"backend": "json"},
        ),
        "embeddings": ComponentCheck(
            ok=True,
            required=True,
            details={
                "provider": container.embedding_provider.provider_name,
                "model": settings.embedding_model,
                "dimension": settings.embedding_dimension,
                "loaded": bool(getattr(container.embedding_provider, "is_loaded", False)),
            },
        ),
        "llm": ComponentCheck(
            ok=llm_ok,
            required=False,
            details={
                "provider": container.llm_provider.provider_name,
                "model": container.llm_provider.model_name,
                "configured": llm_ok,
            },
        ),
    }
    required_ok = all(check.ok for check in checks.values() if check.required)
    degraded = any(not check.ok for check in checks.values() if not check.required)
    if not required_ok:
        response.status_code = 503
    return ReadinessResponse(
        status="ready" if required_ok else "not_ready",
        service=settings.app_name,
        version=__version__,
        degraded=degraded,
        checks=checks,
    )
