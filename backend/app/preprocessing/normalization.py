"""Unicode normalization and document-level preprocessing."""

from __future__ import annotations

import unicodedata

from app.ingestion.models import ParsedDocument, Segment
from app.preprocessing.cleaning import clean_text
from app.utils.errors import ParseError


def normalize_text(text: str) -> str:
    """Normalize unicode compatibility forms and clean whitespace."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    return clean_text(normalized)


def normalize_document(document: ParsedDocument) -> ParsedDocument:
    """Normalize every segment and rebuild the combined document content."""
    normalized_segments: list[Segment] = []
    dropped_empty = 0
    for segment in document.segments:
        text = normalize_text(segment.text)
        if not text:
            dropped_empty += 1
            continue
        normalized_segments.append(segment.model_copy(update={"text": text}))
    if not normalized_segments:
        raise ParseError("Document contains no extractable text after preprocessing.")

    content = "\n\n".join(segment.text for segment in normalized_segments)
    metadata = dict(document.metadata)
    if dropped_empty:
        metadata["empty_segment_count"] = int(metadata.get("empty_segment_count", 0)) + dropped_empty
    return ParsedDocument(
        content=content,
        segments=normalized_segments,
        metadata=metadata,
        page_count=document.page_count,
        sheet_names=document.sheet_names,
        headings=document.headings,
        columns=document.columns,
    )
