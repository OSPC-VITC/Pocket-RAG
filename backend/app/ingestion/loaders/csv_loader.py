"""CSV loader backed by pandas."""

from __future__ import annotations

import io

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import decode_text_bytes, render_markdown_table, title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError, ResourceLimitError


class CSVLoader(BaseLoader):
    """Extract column names and rows from CSV content as a markdown table."""

    file_type = "csv"

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        try:
            import pandas as pd
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise ParseError("pandas is not installed; cannot parse CSV documents.") from exc

        try:
            text, encoding = decode_text_bytes(data)
        except Exception as exc:
            raise ParseError(f"Failed to decode CSV document: {type(exc).__name__}") from exc

        try:
            frame = pd.read_csv(
                io.StringIO(text),
                dtype=str,
                keep_default_na=False,
                na_filter=False,
            )
        except pd.errors.EmptyDataError as exc:
            raise ParseError("CSV document is empty.") from exc
        except Exception as exc:
            raise ParseError(f"Failed to parse CSV document: {type(exc).__name__}") from exc

        row_count = int(len(frame))
        if row_count > limits.max_table_rows:
            raise ResourceLimitError(
                f"CSV has {row_count} rows, exceeding the configured limit of {limits.max_table_rows}."
            )
        columns = [str(column) for column in frame.columns]
        if not columns:
            raise ParseError("CSV document has no columns.")

        rows = frame.astype(str).values.tolist()
        table = render_markdown_table(columns, rows)
        content = f"## CSV: {title_from_filename(filename)}\n\n{table}"
        metadata = {
            "title": title_from_filename(filename),
            "encoding": encoding,
            "columns": columns,
            "column_count": len(columns),
            "row_count": row_count,
        }
        return ParsedDocument(
            content=content,
            segments=[Segment(text=content)],
            metadata=metadata,
            columns=columns,
        )
