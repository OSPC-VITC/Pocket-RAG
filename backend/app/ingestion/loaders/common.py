"""Shared helpers for document loaders."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath
from typing import Any


def decode_text_bytes(data: bytes) -> tuple[str, str]:
    """Decode uploaded text bytes and return ``(text, encoding)``."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", data, 0, 1, "unable to decode text content")


def title_from_filename(filename: str) -> str:
    """Derive a readable title from a filename."""
    stem = PurePosixPath(filename).stem.replace("_", " ").replace("-", " ").strip()
    return stem or "Untitled"


def escape_table_cell(value: Any) -> str:
    """Escape a value for a markdown table cell."""
    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return text.replace("|", "\\|").replace("\n", " ")


def render_markdown_table(columns: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """Render a header and rows as a markdown table."""
    header = "| " + " | ".join(escape_table_cell(col) for col in columns) + " |"
    separator = "| " + " | ".join("---" for _ in columns) + " |"
    lines = [header, separator]
    for row in rows:
        cells = list(row)
        if len(cells) < len(columns):
            cells.extend([""] * (len(columns) - len(cells)))
        lines.append("| " + " | ".join(escape_table_cell(cell) for cell in cells[: len(columns)]) + " |")
    return "\n".join(lines)
