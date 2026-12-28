"""Domain exceptions shared across the backend.

Services raise these exceptions; the API layer translates them into consistent
HTTP error envelopes without exposing internal details.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base error with a stable machine-readable code and HTTP status."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str = "An unexpected error occurred.",
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}


class ConfigurationError(AppError):
    """Raised when a required setting or credential is missing or invalid."""

    status_code = 503
    code = "configuration_error"


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    status_code = 404
    code = "not_found"


class DuplicateDocumentError(AppError):
    """Raised when a document with identical content already exists."""

    status_code = 409
    code = "duplicate_document"

    def __init__(self, message: str, *, document_id: str | None = None) -> None:
        super().__init__(message, details={"document_id": document_id} if document_id else None)


class FileValidationError(AppError):
    """Raised when an uploaded file fails validation."""

    status_code = 400
    code = "invalid_file"


class UnsupportedFileTypeError(FileValidationError):
    """Raised when the file type or extension is not supported."""

    status_code = 415
    code = "unsupported_file_type"


class FileTooLargeError(FileValidationError):
    """Raised when an upload exceeds the configured size limit."""

    status_code = 413
    code = "file_too_large"


class EmptyFileError(FileValidationError):
    """Raised when an uploaded file has no content."""

    code = "empty_file"


class ParseError(AppError):
    """Raised when a validated file cannot be parsed."""

    status_code = 422
    code = "parse_error"


class ResourceLimitError(ParseError):
    """Raised when a document exceeds configured parsing limits."""

    code = "resource_limit_exceeded"


class IngestionError(AppError):
    """Raised when the ingestion pipeline fails."""

    status_code = 500
    code = "ingestion_failed"


class EmbeddingError(AppError):
    """Raised when embedding generation fails."""

    status_code = 503
    code = "embedding_failed"


class VectorStoreError(AppError):
    """Raised when a vector store operation fails."""

    status_code = 503
    code = "vector_store_error"


class VectorStoreConnectionError(VectorStoreError):
    """Raised when the vector store cannot be reached."""

    code = "vector_store_connection_error"


class VectorStoreDimensionError(VectorStoreError):
    """Raised when embedding dimensions do not match the collection."""

    code = "embedding_dimension_mismatch"
    status_code = 400


class BM25IndexError(AppError):
    """Raised when the persistent BM25 index fails."""

    status_code = 503
    code = "bm25_index_error"


class RetrievalError(AppError):
    """Raised when retrieval fails."""

    status_code = 503
    code = "retrieval_failed"


class RerankError(AppError):
    """Raised when reranking fails in strict mode."""

    status_code = 503
    code = "reranking_failed"


class GenerationError(AppError):
    """Raised when the LLM provider fails."""

    status_code = 502
    code = "generation_failed"


class GenerationRateLimitError(GenerationError):
    """Raised when the LLM provider rate limit is exhausted."""

    status_code = 429
    code = "generation_rate_limited"


class GenerationAuthError(GenerationError):
    """Raised when the LLM provider rejects the configured credentials."""

    status_code = 503
    code = "generation_auth_failed"


class GuardrailViolationError(AppError):
    """Raised when an input guardrail blocks a request."""

    status_code = 400
    code = "guardrail_blocked"

    def __init__(self, message: str, *, guardrail: str = "input_guard", reason: str = "") -> None:
        super().__init__(message, details={"guardrail": guardrail, "reason": reason})


class EvaluationError(AppError):
    """Raised when retrieval evaluation cannot be executed."""

    status_code = 400
    code = "evaluation_failed"


class RateLimitError(AppError):
    """Raised when a client exceeds the request rate limit."""

    status_code = 429
    code = "rate_limit_exceeded"
