"""BM25 tokenizers."""

from __future__ import annotations

import re

_SIMPLE_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: str, mode: str = "simple") -> list[str]:
    """Tokenize text for BM25 indexing or querying."""
    lowered = text.lower()
    if mode == "simple":
        return _SIMPLE_TOKEN_RE.findall(lowered)
    if mode == "whitespace":
        return lowered.split()
    raise ValueError(f"Unsupported BM25 tokenization mode: {mode}")
