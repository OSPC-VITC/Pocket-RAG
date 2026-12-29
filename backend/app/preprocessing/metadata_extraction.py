"""Document metadata extraction and enrichment."""

from __future__ import annotations

import re
from typing import Any

from app.ingestion.models import ParsedDocument
from app.utils.serialization import to_jsonable

_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)


def extract_document_metadata(document: ParsedDocument, filename: str, file_type: str) -> ParsedDocument:
    """Attach derived metadata (title, headings, counts, page/sheet info)."""
    headings = list(document.headings)
    if not headings:
        headings = [match.group(1).strip() for match in _HEADING_RE.finditer(document.content)]
    if not headings:
        meta_headings = document.metadata.get("headings")
        if isinstance(meta_headings, list):
            headings = [str(item) for item in meta_headings]

    metadata = dict(document.metadata)
    title = str(metadata.get("title") or "").strip()
    if not title:
        title = headings[0] if headings else filename
    metadata["title"] = title

    page_count = document.page_count
    if page_count is None and isinstance(metadata.get("page_count"), int):
        page_count = int(metadata["page_count"])
    if page_count is not None:
        metadata["page_count"] = page_count

    sheet_names = list(document.sheet_names)
    if not sheet_names:
        raw_sheets = metadata.get("sheet_names")
        if isinstance(raw_sheets, list):
            sheet_names = [str(item) for item in raw_sheets]
    if sheet_names:
        metadata["sheet_names"] = sheet_names

    columns = list(document.columns)
    if not columns:
        raw_columns = metadata.get("columns")
        if isinstance(raw_columns, list):
            columns = [str(item) for item in raw_columns]
    if columns:
        metadata["columns"] = columns

    metadata.update(
        {
            "filename": filename,
            "file_type": file_type,
            "headings": headings,
            "heading_count": len(headings),
            "word_count": len(document.content.split()),
            "char_count": len(document.content),
        }
    )
    metadata = to_jsonable(metadata)

    return ParsedDocument(
        content=document.content,
        segments=document.segments,
        metadata=metadata,
        page_count=page_count,
        sheet_names=sheet_names,
        headings=headings,
        columns=columns,
    )


def heading_outline(document: ParsedDocument) -> list[dict[str, Any]]:
    """Extract markdown headings with their levels from a document."""
    outline: list[dict[str, Any]] = []
    for match in _HEADING_RE.finditer(document.content):
        marker = match.group(0).strip().split(" ", 1)[0]
        outline.append({"level": marker.count("#"), "title": match.group(1).strip()})
    return outline
