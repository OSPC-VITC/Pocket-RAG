"""Text cleaning helpers."""

from __future__ import annotations

import re

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\u2060\ufeff]")
_SPACE_CHARS_RE = re.compile(r"[\u00a0\u2007\u202f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Clean text while preserving headings, paragraphs and table structure."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _ZERO_WIDTH_RE.sub("", text)
    text = _SPACE_CHARS_RE.sub(" ", text)
    text = _CONTROL_RE.sub("", text)
    text = text.replace("\t", " ")

    cleaned_lines: list[str] = []
    for line in text.split("\n"):
        line = line.rstrip()
        line = _MULTI_SPACE_RE.sub(" ", line)
        cleaned_lines.append(line)
    text = "\n".join(cleaned_lines)
    text = _MULTI_BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()
