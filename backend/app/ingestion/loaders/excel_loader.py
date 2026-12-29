"""Excel (.xlsx and .xls) loader preserving sheet names, headers and rows."""

from __future__ import annotations

import io
from typing import Any

from app.ingestion.loaders.base import BaseLoader
from app.ingestion.loaders.common import render_markdown_table, title_from_filename
from app.ingestion.models import ParsedDocument, ParsingLimits, Segment
from app.utils.errors import ParseError, ResourceLimitError


class ExcelLoader(BaseLoader):
    """Load every worksheet as a named structured segment."""

    file_type = "xlsx"

    def __init__(self, file_type: str = "xlsx") -> None:
        self.file_type = file_type

    def _read_workbook(self, data: bytes, file_type: str) -> dict[str, Any]:
        try:
            import pandas as pd
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise ParseError("pandas is not installed; cannot parse Excel documents.") from exc

        engine = "openpyxl" if file_type == "xlsx" else "xlrd"
        try:
            return pd.read_excel(
                io.BytesIO(data),
                sheet_name=None,
                engine=engine,
                keep_default_na=False,
                na_filter=False,
            )
        except Exception as exc:
            raise ParseError(f"Failed to parse Excel document: {type(exc).__name__}") from exc

    @staticmethod
    def _cell_to_text(value: Any) -> str:
        if value is None:
            return ""
        return str(value)

    def parse(self, data: bytes, filename: str, limits: ParsingLimits) -> ParsedDocument:
        import pandas as pd

        sheets = self._read_workbook(data, self.file_type)
        if not sheets:
            raise ParseError("Excel workbook contains no worksheets.")
        if len(sheets) > limits.max_sheets:
            raise ResourceLimitError(
                f"Workbook has {len(sheets)} sheets, exceeding the configured limit of {limits.max_sheets}."
            )

        segments: list[Segment] = []
        sheet_metadata: list[dict[str, Any]] = []
        all_sheet_names = list(sheets.keys())
        empty_sheets: list[str] = []
        first_columns: list[str] = []
        headers: list[str] = []

        for sheet_name, frame in sheets.items():
            row_count = int(len(frame))
            if row_count > limits.max_table_rows:
                raise ResourceLimitError(
                    f"Sheet {sheet_name!r} has {row_count} rows, exceeding the configured limit of {limits.max_table_rows}."
                )
            columns = [str(column) for column in frame.columns]
            sheet_info: dict[str, Any] = {
                "name": str(sheet_name),
                "columns": columns,
                "row_count": row_count,
            }
            sheet_metadata.append(sheet_info)
            if not columns:
                empty_sheets.append(str(sheet_name))
                continue
            if not first_columns:
                first_columns = columns

            rows: list[list[str]] = []
            for row in frame.values.tolist():
                rows.append(["" if (isinstance(v, float) and pd.isna(v)) else self._cell_to_text(v) for v in row])
            table = render_markdown_table(columns, rows)
            heading = f"## Sheet: {sheet_name}"
            headers.append(str(sheet_name))
            segments.append(
                Segment(
                    text=f"{heading}\n\n{table}",
                    sheet_name=str(sheet_name),
                    section=str(sheet_name),
                    metadata={"sheet_name": str(sheet_name), "columns": columns, "row_count": row_count},
                )
            )

        if not segments:
            raise ParseError("Excel workbook contains no readable data.")

        title = title_from_filename(filename)
        metadata: dict[str, Any] = {
            "title": title,
            "sheet_names": all_sheet_names,
            "sheets": sheet_metadata,
            "columns": first_columns,
            "row_count": sum(int(info["row_count"]) for info in sheet_metadata),
            "headings": headers,
        }
        if empty_sheets:
            metadata["empty_sheets"] = empty_sheets

        content = "\n\n".join(segment.text for segment in segments)
        return ParsedDocument(
            content=content,
            segments=segments,
            metadata=metadata,
            sheet_names=all_sheet_names,
            headings=headers,
            columns=first_columns,
        )
