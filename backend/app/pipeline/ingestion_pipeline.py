"""Document ingestion, reindexing and deletion pipeline with rollback."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from app.chunking.chunking_service import ChunkingService
from app.chunking.models import Chunk
from app.config import Settings
from app.embeddings.embedding_service import EmbeddingService
from app.ingestion.loaders import parse_document
from app.ingestion.models import (
    DeleteResult,
    IngestionResult,
    ParsedDocument,
    ParsingLimits,
    ReindexResult,
    ValidatedFile,
)
from app.ingestion.validation.file_validation import FileValidator
from app.observability.logging.logger import get_logger
from app.observability.monitoring.metrics import MetricsRegistry
from app.preprocessing.metadata_extraction import extract_document_metadata
from app.preprocessing.normalization import normalize_document
from app.retrieval.bm25.bm25_index import BM25Document, BM25Index
from app.storage.file_storage import FileStorage
from app.storage.metadata_storage import MetadataStorage
from app.storage.models import DocumentRecord
from app.utils.errors import (
    AppError,
    FileValidationError,
    IngestionError,
    NotFoundError,
)
from app.utils.identifiers import new_document_id, utc_now_iso
from app.utils.serialization import scalar_metadata, to_jsonable
from app.vector_store.interfaces.vector_store import VectorRecord, VectorStore

logger = get_logger(__name__)

# Keys computed by loaders/preprocessing rather than supplied by the user.
_COMPUTED_METADATA_KEYS = {
    "title",
    "filename",
    "file_type",
    "headings",
    "heading_count",
    "word_count",
    "char_count",
    "page_count",
    "sheet_names",
    "columns",
    "sheets",
    "empty_sheets",
    "empty_pages",
    "empty_page_count",
    "empty_segment_count",
    "row_count",
    "column_count",
    "paragraph_count",
    "table_count",
}


class IngestionPipeline:
    """Coordinate validation, parsing, chunking, embedding and persistent indexes."""

    def __init__(
        self,
        *,
        settings: Settings,
        metadata_storage: MetadataStorage,
        file_storage: FileStorage,
        chunking_service: ChunkingService,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        bm25_index: BM25Index,
        file_validator: FileValidator | None = None,
        metrics: MetricsRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.metadata_storage = metadata_storage
        self.file_storage = file_storage
        self.chunking_service = chunking_service
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_index = bm25_index
        self.file_validator = file_validator or FileValidator(settings)
        self.metrics = metrics

    # ------------------------------------------------------------------ helpers
    def _limits(self) -> ParsingLimits:
        return ParsingLimits(
            max_pdf_pages=self.settings.max_pdf_pages,
            max_table_rows=self.settings.max_table_rows,
            max_sheets=self.settings.max_sheets_per_workbook,
            max_docx_blocks=self.settings.max_docx_blocks,
        )

    def _parse_and_normalize(
        self,
        data: bytes,
        filename: str,
        file_type: str,
        user_metadata: dict[str, Any],
    ) -> ParsedDocument:
        parsed = parse_document(data, filename, file_type, self._limits())
        if user_metadata:
            parsed = parsed.model_copy(update={"metadata": {**parsed.metadata, **user_metadata}})
        normalized = normalize_document(parsed)
        return extract_document_metadata(normalized, filename, file_type)

    def _build_vector_records(self, chunks: list[Chunk], embeddings: list[list[float]]) -> list[VectorRecord]:
        return [
            VectorRecord(
                id=chunk.chunk_id,
                document=chunk.text,
                embedding=embedding,
                metadata=scalar_metadata(chunk.metadata),
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]

    @staticmethod
    def _build_bm25_documents(chunks: list[Chunk]) -> list[BM25Document]:
        return [
            BM25Document(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                text=chunk.text,
                metadata=dict(chunk.metadata),
            )
            for chunk in chunks
        ]

    def _safe_rollback(self, label: str, action: Callable[[], Any]) -> None:
        try:
            action()
        except Exception as exc:
            logger.error(
                "ingestion.rollback_failed",
                extra={"rollback": label, "error_type": type(exc).__name__},
            )

    def _increment(self, name: str, **labels: Any) -> None:
        if self.metrics is not None:
            self.metrics.increment(name, **labels)

    # ------------------------------------------------------------------- ingest
    def ingest(
        self,
        data: bytes,
        filename: str | None,
        metadata: dict[str, Any] | None = None,
    ) -> IngestionResult:
        """Ingest a single uploaded document, returning duplicate status when identical."""
        started_all = time.perf_counter()
        timings: dict[str, float] = {}

        if metadata is not None and not isinstance(metadata, dict):
            raise FileValidationError("Document metadata must be a JSON object.")
        user_metadata: dict[str, Any] = dict(to_jsonable(metadata or {}))

        timings["validation_ms"] = 0.0
        started = time.perf_counter()
        validated: ValidatedFile = self.file_validator.validate(data, filename)
        timings["validation_ms"] = round((time.perf_counter() - started) * 1000, 3)

        if self.settings.duplicate_detection_enabled:
            existing = self.metadata_storage.find_by_content_hash(validated.content_hash)
            # Deduplicate only inside the same knowledge workspace. Identical files
            # uploaded to different workspaces must stay isolated from each other.
            same_workspace = existing is not None and (existing.metadata or {}).get(
                "workspace_id"
            ) == user_metadata.get("workspace_id")
            if existing is not None and same_workspace:
                timings["total_ms"] = round((time.perf_counter() - started_all) * 1000, 3)
                logger.info(
                    "ingestion.duplicate_skipped",
                    extra={"document_id": existing.document_id, "file_type": validated.file_type},
                )
                self._increment("ingestion_duplicates_total")
                return IngestionResult(
                    status="duplicate",
                    document=existing,
                    chunk_count=existing.chunk_count,
                    timings_ms=timings,
                )

        started = time.perf_counter()
        document = self._parse_and_normalize(
            data, validated.filename, validated.file_type, user_metadata
        )
        timings["parsing_ms"] = round((time.perf_counter() - started) * 1000, 3)

        document_id = new_document_id()
        started = time.perf_counter()
        chunks = self.chunking_service.chunk_document(
            document_id, document, validated.filename, validated.file_type
        )
        timings["chunking_ms"] = round((time.perf_counter() - started) * 1000, 3)

        started = time.perf_counter()
        embeddings = self.embedding_service.embed_documents([chunk.text for chunk in chunks])
        timings["embedding_ms"] = round((time.perf_counter() - started) * 1000, 3)

        vector_records = self._build_vector_records(chunks, embeddings)
        bm25_documents = self._build_bm25_documents(chunks)

        now = utc_now_iso()
        record = DocumentRecord(
            document_id=document_id,
            filename=validated.filename,
            file_type=validated.file_type,
            extension=validated.extension,
            content_hash=validated.content_hash,
            size_bytes=validated.size_bytes,
            upload_time=now,
            updated_at=now,
            page_count=document.page_count,
            sheet_names=list(document.sheet_names),
            chunk_count=len(chunks),
            status="indexed",
            metadata=document.metadata,
        )

        # Persist with compensating actions so a failure leaves no partial document.
        file_written = False
        vectors_written = False
        bm25_written = False
        try:
            started = time.perf_counter()
            self.file_storage.save(document_id, validated.extension, data)
            file_written = True
            timings["file_storage_ms"] = round((time.perf_counter() - started) * 1000, 3)

            started = time.perf_counter()
            self.vector_store.add_documents(vector_records)
            vectors_written = True
            timings["vector_store_ms"] = round((time.perf_counter() - started) * 1000, 3)

            started = time.perf_counter()
            self.bm25_index.add_documents(bm25_documents)
            bm25_written = True
            timings["bm25_ms"] = round((time.perf_counter() - started) * 1000, 3)

            started = time.perf_counter()
            self.metadata_storage.save_document(record)
            timings["metadata_ms"] = round((time.perf_counter() - started) * 1000, 3)
        except Exception as exc:
            logger.warning(
                "ingestion.failed_rolling_back",
                extra={"document_id": document_id, "error_type": type(exc).__name__},
            )
            if bm25_written:
                self._safe_rollback(
                    "bm25", lambda: self.bm25_index.delete_documents(document_id=document_id)
                )
            if vectors_written:
                self._safe_rollback(
                    "vector_store",
                    lambda: self.vector_store.delete_documents(document_id=document_id),
                )
            if file_written:
                self._safe_rollback(
                    "file_storage", lambda: self.file_storage.delete(document_id, validated.extension)
                )
            self._increment("ingestion_failures_total")
            if isinstance(exc, AppError):
                raise
            raise IngestionError(f"Document ingestion failed: {type(exc).__name__}") from exc

        timings["total_ms"] = round((time.perf_counter() - started_all) * 1000, 3)
        self._increment("ingestion_requests_total", status="ingested")
        logger.info(
            "ingestion.completed",
            extra={
                "document_id": document_id,
                "file_type": validated.file_type,
                "size_bytes": validated.size_bytes,
                "chunk_count": len(chunks),
                "timings_ms": timings,
            },
        )
        return IngestionResult(
            status="ingested",
            document=record,
            chunk_count=len(chunks),
            timings_ms=timings,
        )

    # ------------------------------------------------------------------ reindex
    def reindex(self, document_id: str) -> ReindexResult:
        """Reparse, re-embed and atomically replace indexes for an existing document."""
        started_all = time.perf_counter()
        timings: dict[str, float] = {}

        record = self.metadata_storage.get_document(document_id)
        if record is None:
            raise NotFoundError(f"Document '{document_id}' was not found.")

        try:
            data = self.file_storage.read(record.document_id, record.extension)
        except FileNotFoundError as exc:
            raise NotFoundError(f"Stored file for document '{document_id}' was not found.") from exc

        custom_metadata = {
            key: value
            for key, value in record.metadata.items()
            if key not in _COMPUTED_METADATA_KEYS
        }
        started = time.perf_counter()
        document = self._parse_and_normalize(data, record.filename, record.file_type, custom_metadata)
        timings["parsing_ms"] = round((time.perf_counter() - started) * 1000, 3)

        started = time.perf_counter()
        chunks = self.chunking_service.chunk_document(
            document_id, document, record.filename, record.file_type
        )
        timings["chunking_ms"] = round((time.perf_counter() - started) * 1000, 3)

        started = time.perf_counter()
        embeddings = self.embedding_service.embed_documents([chunk.text for chunk in chunks])
        timings["embedding_ms"] = round((time.perf_counter() - started) * 1000, 3)

        new_vectors = self._build_vector_records(chunks, embeddings)
        new_bm25 = self._build_bm25_documents(chunks)

        started = time.perf_counter()
        old_vectors = self.vector_store.get_documents(document_id=document_id)
        old_bm25 = self.bm25_index.get_documents(document_id=document_id)
        timings["snapshot_ms"] = round((time.perf_counter() - started) * 1000, 3)

        updated_record = record.model_copy(
            update={
                "updated_at": utc_now_iso(),
                "page_count": document.page_count,
                "sheet_names": list(document.sheet_names),
                "chunk_count": len(chunks),
                "status": "indexed",
                "metadata": document.metadata,
            }
        )

        def restore_indexes() -> None:
            self._safe_rollback(
                "vector_store",
                lambda: (
                    self.vector_store.delete_documents(document_id=document_id),
                    self.vector_store.add_documents(old_vectors) if old_vectors else None,
                ),
            )
            self._safe_rollback(
                "bm25",
                lambda: (
                    self.bm25_index.delete_documents(document_id=document_id),
                    self.bm25_index.add_documents(old_bm25) if old_bm25 else None,
                ),
            )

        try:
            started = time.perf_counter()
            self.vector_store.delete_documents(document_id=document_id)
            self.vector_store.add_documents(new_vectors)
            timings["vector_store_ms"] = round((time.perf_counter() - started) * 1000, 3)

            started = time.perf_counter()
            self.bm25_index.delete_documents(document_id=document_id)
            self.bm25_index.add_documents(new_bm25)
            timings["bm25_ms"] = round((time.perf_counter() - started) * 1000, 3)

            started = time.perf_counter()
            if not self.metadata_storage.update_document(updated_record):
                raise NotFoundError(f"Document '{document_id}' was not found.")
            timings["metadata_ms"] = round((time.perf_counter() - started) * 1000, 3)
        except Exception as exc:
            logger.warning(
                "reindex.failed_rolling_back",
                extra={"document_id": document_id, "error_type": type(exc).__name__},
            )
            restore_indexes()
            self._increment("reindex_failures_total")
            if isinstance(exc, AppError):
                raise
            raise IngestionError(f"Document reindex failed: {type(exc).__name__}") from exc

        timings["total_ms"] = round((time.perf_counter() - started_all) * 1000, 3)
        self._increment("reindex_requests_total")
        logger.info(
            "reindex.completed",
            extra={"document_id": document_id, "chunk_count": len(chunks), "timings_ms": timings},
        )
        return ReindexResult(
            status="reindexed",
            document=updated_record,
            chunk_count=len(chunks),
            timings_ms=timings,
        )

    # ------------------------------------------------------------------- delete
    def delete(self, document_id: str) -> DeleteResult:
        """Delete a document's vectors, lexical entries, stored file and metadata."""
        record = self.metadata_storage.get_document(document_id)
        if record is None:
            raise NotFoundError(f"Document '{document_id}' was not found.")

        old_vectors = self.vector_store.get_documents(document_id=document_id)
        old_bm25 = self.bm25_index.get_documents(document_id=document_id)
        file_existed = self.file_storage.exists(document_id, record.extension)
        file_bytes = self.file_storage.read(document_id, record.extension) if file_existed else None

        try:
            deleted_vectors = self.vector_store.delete_documents(document_id=document_id)
            deleted_bm25 = self.bm25_index.delete_documents(document_id=document_id)
            file_deleted = self.file_storage.delete(document_id, record.extension)
            removed = self.metadata_storage.delete_document(document_id)
            if not removed:
                raise NotFoundError(f"Document '{document_id}' was not found.")
        except Exception as exc:
            logger.warning(
                "delete.failed_rolling_back",
                extra={"document_id": document_id, "error_type": type(exc).__name__},
            )

            def rollback() -> None:
                if old_vectors:
                    self.vector_store.add_documents(old_vectors)
                if old_bm25:
                    self.bm25_index.add_documents(old_bm25)
                if file_bytes is not None:
                    self.file_storage.save(document_id, record.extension, file_bytes)

            self._safe_rollback("delete", rollback)
            if isinstance(exc, AppError):
                raise
            raise IngestionError(f"Document deletion failed: {type(exc).__name__}") from exc

        self._increment("delete_requests_total")
        logger.info(
            "delete.completed",
            extra={
                "document_id": document_id,
                "deleted_vectors": deleted_vectors,
                "deleted_bm25_entries": deleted_bm25,
                "file_deleted": file_deleted,
            },
        )
        return DeleteResult(
            document_id=document_id,
            deleted_vectors=deleted_vectors,
            deleted_bm25_entries=deleted_bm25,
            file_deleted=file_deleted,
        )
