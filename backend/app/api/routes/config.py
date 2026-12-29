"""Public runtime configuration endpoint (no secrets)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app import __version__
from app.api.routes.ingestion import MAX_BATCH_FILES
from app.api.schemas.config import PublicConfigResponse
from app.dependencies import AppContainer, get_container

router = APIRouter(tags=["config"])


@router.get(
    "/config",
    response_model=PublicConfigResponse,
    summary="Public upload, query and capability limits",
)
def public_config(container: AppContainer = Depends(get_container)) -> PublicConfigResponse:
    """Expose non-secret limits so clients do not hardcode backend configuration."""
    settings = container.settings
    return PublicConfigResponse(
        service=settings.app_name,
        version=__version__,
        api_v1_prefix=settings.api_v1_prefix,
        max_upload_size_mb=settings.max_upload_size_mb,
        max_upload_size_bytes=settings.upload_size_bytes,
        allowed_extensions=list(settings.allowed_extensions),
        max_batch_files=MAX_BATCH_FILES,
        max_query_length=settings.input_max_length,
        max_context_tokens=settings.context_max_tokens,
        retrieval_modes=["hybrid", "semantic", "bm25"],
        reranker_enabled=settings.reranker_enabled,
    )
