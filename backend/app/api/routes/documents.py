"""Document management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.schemas.documents import DocumentListResponse
from app.dependencies import AppContainer, get_container
from app.ingestion.models import DeleteResult, ReindexResult
from app.storage.models import DocumentRecord
from app.utils.errors import NotFoundError

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse, summary="List ingested documents")
def list_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    workspace_id: str | None = Query(
        default=None,
        min_length=1,
        max_length=128,
        description="Only return documents tagged with this knowledge-workspace id",
    ),
    container: AppContainer = Depends(get_container),
) -> DocumentListResponse:
    """Return documents ordered by upload time (newest first)."""
    items, total = container.metadata_storage.list_documents(
        limit=limit, offset=offset, workspace_id=workspace_id
    )
    return DocumentListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentRecord, summary="Get document metadata")
def get_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> DocumentRecord:
    """Return stored metadata for one document."""
    record = container.metadata_storage.get_document(document_id)
    if record is None:
        raise NotFoundError(f"Document '{document_id}' was not found.")
    return record


@router.delete("/{document_id}", response_model=DeleteResult, summary="Delete a document")
def delete_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> DeleteResult:
    """Delete a document and remove its vectors, BM25 entries, file and metadata."""
    return container.ingestion_pipeline.delete(document_id)


@router.post(
    "/{document_id}/reindex",
    response_model=ReindexResult,
    summary="Reindex a stored document",
)
def reindex_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> ReindexResult:
    """Reparse, re-chunk, re-embed and replace indexes for an existing document."""
    return container.ingestion_pipeline.reindex(document_id)
