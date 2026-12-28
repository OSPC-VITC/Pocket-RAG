"""Helpers for converting values into JSON/Chroma friendly metadata."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

SCALAR_TYPES = (str, int, float, bool)


def to_jsonable(value: Any) -> Any:
    """Recursively convert a value into JSON-serializable primitives."""
    if value is None or isinstance(value, SCALAR_TYPES):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(v) for v in value]
    return str(value)


def scalar_metadata(metadata: Mapping[str, Any]) -> dict[str, str | int | float | bool]:
    """Keep only scalar metadata values accepted by vector stores."""
    result: dict[str, str | int | float | bool] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, bool):
            result[str(key)] = value
        elif isinstance(value, (int, float)):
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                continue
            result[str(key)] = value
        elif isinstance(value, str):
            result[str(key)] = value
        else:
            continue
    return result


def estimate_tokens(text: str) -> int:
    """Estimate token count with a deterministic character-based heuristic."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))
