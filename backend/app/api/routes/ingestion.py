"""Document ingestion endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.schemas.documents import BatchIngestItem, BatchIngestResponse, ItemError
from app.dependencies import AppContainer, get_container
from app.ingestion.models import IngestionResult
from app.observability.logging.logger import get_logger
from app.utils.errors import AppError

logger = get_logger(__name__)

router = APIRouter(tags=["ingestion"])

MAX_BATCH_FILES = 20


def _validation_error(message: str, *, field: str) -> AppError:
    return AppError(
        message,
        code="validation_error",
        status_code=422,
        details={"field": field},
    )


def _parse_metadata(raw: str | None) -> dict[str, Any]:
    if raw is None or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _validation_error("The 'metadata' form field must be valid JSON.", field="metadata") from exc
    if not isinstance(parsed, dict):
        raise _validation_error("The 'metadata' form field must be a JSON object.", field="metadata")
    return parsed


async def _read_upload(upload: UploadFile, container: AppContainer) -> bytes:
    limit = container.settings.upload_size_bytes
    try:
        # Read at most one byte over the limit so oversized uploads are rejected
        # without buffering the entire body.
        data = await upload.read(limit + 1)
    finally:
        await upload.close()
    return data


@router.post(
    "/ingest",
    response_model=IngestionResult,
    status_code=201,
    summary="Ingest a single document",
    responses={
        200: {"model": IngestionResult, "description": "Identical document already ingested"},
        400: {"description": "Invalid file"},
        413: {"description": "File too large"},
        415: {"description": "Unsupported file type"},
        422: {"description": "Parse or metadata error"},
    },
)
async def ingest_document(
    response: Response,
    file: UploadFile = File(..., description="Document to ingest"),
    metadata: str | None = Form(
        None,
        description="Optional JSON object with custom metadata (for example {\"category\":\"hr\"})",
    ),
    container: AppContainer = Depends(get_container),
) -> IngestionResult:
    """Validate, parse, chunk, embed and index one uploaded document."""
    parsed_metadata = _parse_metadata(metadata)
    data = await _read_upload(file, container)
    result: IngestionResult = await run_in_threadpool(
        container.ingestion_pipeline.ingest, data, file.filename, parsed_metadata
    )
    if result.status == "duplicate":
        response.status_code = 200
    return result


@router.post(
    "/ingest/batch",
    response_model=BatchIngestResponse,
    summary="Ingest multiple documents",
)
async def ingest_batch(
    files: list[UploadFile] = File(..., description="Documents to ingest"),
    metadata: str | None = Form(None, description="Optional JSON object applied to every file"),
    container: AppContainer = Depends(get_container),
) -> BatchIngestResponse:
    """Ingest files sequentially; failures are reported per file without aborting the batch."""
    if len(files) > MAX_BATCH_FILES:
        for upload in files:
            await upload.close()
        raise AppError(
            f"A batch can contain at most {MAX_BATCH_FILES} files.",
            code="validation_error",
            status_code=400,
            details={"field": "files", "max_files": MAX_BATCH_FILES},
        )
    if not files:
        raise AppError(
            "At least one file is required.",
            code="validation_error",
            status_code=400,
            details={"field": "files"},
        )
    parsed_metadata = _parse_metadata(metadata)
    items: list[BatchIngestItem] = []
    for upload in files:
        display_name = (upload.filename or "upload")[:255]
        data = await _read_upload(upload, container)
        try:
            result: IngestionResult = await run_in_threadpool(
                container.ingestion_pipeline.ingest, data, upload.filename, parsed_metadata
            )
            items.append(
                BatchIngestItem(
                    filename=result.document.filename,
                    status=result.status,
                    document_id=result.document.document_id,
                    chunk_count=result.chunk_count,
                    timings_ms=result.timings_ms,
                )
            )
        except AppError as exc:
            items.append(
                BatchIngestItem(
                    filename=display_name,
                    status="failed",
                    error=ItemError(
                        code=exc.code,
                        message=exc.message,
                        details=exc.details or None,
                    ),
                )
            )
        except Exception as exc:
            logger.warning(
                "ingestion.batch_item_failed",
                extra={"error_type": type(exc).__name__},
            )
            items.append(
                BatchIngestItem(
                    filename=display_name,
                    status="failed",
                    error=ItemError(code="ingestion_failed", message="File ingestion failed."),
                )
            )
    return BatchIngestResponse(
        total=len(items),
        ingested=sum(1 for item in items if item.status == "ingested"),
        duplicates=sum(1 for item in items if item.status == "duplicate"),
        failed=sum(1 for item in items if item.status == "failed"),
        items=items,
    )
