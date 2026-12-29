"""Word (.docx) loader preserving paragraphs, headings and tables."""

from __future__ import annotations

import io
import re
from typing import Any

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import render_markdown_table, title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError, ResourceLimitError
from app.utils.serialization import to_jsonable

_HEADING_RE = re.compile(r"^Heading\s+(\d+)$", re.IGNORECASE)


class DOCXLoader(BaseLoader):
    """Extract document body elements in order as structured markdown-ish text."""

    file_type = "docx"

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        try:
            from docx import Document
            from docx.table import Table
            from docx.text.paragraph import Paragraph
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise ParseError("python-docx is not installed; cannot parse DOCX documents.") from exc

        try:
            document = Document(io.BytesIO(data))
        except Exception as exc:
            raise ParseError(f"Failed to open DOCX document: {type(exc).__name__}") from exc

        blocks: list[str] = []
        headings: list[str] = []
        paragraph_count = 0
        table_count = 0
        block_count = 0

        try:
            for child in document.element.body.iterchildren():
                tag = str(child.tag).rsplit("}", 1)[-1]
                if tag not in {"p", "tbl"}:
                    continue
                block_count += 1
                if block_count > limits.max_docx_blocks:
                    raise ResourceLimitError(
                        f"DOCX has more than {limits.max_docx_blocks} blocks."
                    )
                if tag == "p":
                    paragraph = Paragraph(child, document)
                    text = paragraph.text.strip()
                    if not text:
                        continue
                    paragraph_count += 1
                    style_name = paragraph.style.name if paragraph.style is not None else ""
                    heading_level = 0
                    if style_name and style_name.lower() == "title":
                        heading_level = 1
                    else:
                        match = _HEADING_RE.match(style_name or "")
                        if match:
                            heading_level = max(1, min(6, int(match.group(1))))
                    if heading_level:
                        headings.append(text)
                        blocks.append(f"{'#' * heading_level} {text}")
                    else:
                        blocks.append(text)
                else:
                    table = Table(child, document)
                    rows = list(table.rows)
                    if not rows:
                        continue
                    if len(rows) - 1 > limits.max_table_rows:
                        raise ResourceLimitError(
                            f"DOCX table has {len(rows) - 1} rows, exceeding the configured limit of {limits.max_table_rows}."
                        )
                    table_count += 1
                    matrix: list[list[str]] = []
                    for row in rows:
                        matrix.append([cell.text.strip().replace("\n", " ") for cell in row.cells])
                    if not matrix:
                        continue
                    columns = matrix[0]
                    rendered = render_markdown_table(columns, matrix[1:])
                    blocks.append(rendered)
        except (ParseError, ResourceLimitError):
            raise
        except Exception as exc:
            raise ParseError(f"Failed to parse DOCX document: {type(exc).__name__}") from exc

        if not blocks:
            raise ParseError("DOCX document contains no extractable content.")

        core: Any = document.core_properties
        metadata: dict[str, Any] = {
            "title": str(getattr(core, "title", "") or "").strip() or title_from_filename(filename),
            "author": str(getattr(core, "author", "") or ""),
            "subject": str(getattr(core, "subject", "") or ""),
            "keywords": str(getattr(core, "keywords", "") or ""),
            "category": str(getattr(core, "category", "") or ""),
            "comments": str(getattr(core, "comments", "") or ""),
            "created": to_jsonable(getattr(core, "created", None)),
            "modified": to_jsonable(getattr(core, "modified", None)),
            "paragraph_count": paragraph_count,
            "table_count": table_count,
            "headings": headings,
        }
        if headings and not str(getattr(core, "title", "") or "").strip():
            metadata["title"] = headings[0]

        content = "\n\n".join(blocks)
        return ParsedDocument(
            content=content,
            segments=[Segment(text=content)],
            metadata=metadata,
            headings=headings,
        )
