"""Load validation files for retrieval evaluation datasets."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from app.evaluation.datasets.models import EvaluationDataset
from app.utils.errors import EvaluationError


def load_evaluation_dataset(path: Path) -> EvaluationDataset:
    """Read and validate an evaluation dataset JSON file."""
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise EvaluationError(
            f"Evaluation dataset file was not found at '{dataset_path}'. "
            "Provide inline queries or create the configured dataset file."
        )
    try:
        raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationError(f"Evaluation dataset could not be read: {type(exc).__name__}") from exc
    try:
        return EvaluationDataset.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error.get('loc', ()))}: {error.get('msg', 'invalid')}"
            for error in exc.errors()[:5]
        )
        raise EvaluationError(f"Evaluation dataset is invalid: {problems}") from exc
