"""Identifier and time helpers."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

DOCUMENT_NAMESPACE = uuid.UUID("8f1d6f4e-3a2b-4c6f-9d1e-6f7a8b9c0d1e")


def new_document_id() -> str:
    """Return a new unique document identifier."""
    return str(uuid.uuid4())


def new_chunk_id(document_id: str, chunk_index: int, text: str) -> str:
    """Return a deterministic unique chunk identifier for a document chunk."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]
    return str(uuid.uuid5(DOCUMENT_NAMESPACE, f"{document_id}:{chunk_index}:{digest}"))


def new_request_id() -> str:
    """Return a new request identifier."""
    return str(uuid.uuid4())


def sha256_hex(data: bytes) -> str:
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


def slug(value: str) -> str:
    """Return a lowercase identifier-safe slug."""
    return "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in value.strip().lower())
