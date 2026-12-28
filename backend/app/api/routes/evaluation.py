"""Retrieval evaluation endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.schemas.retrieval import EvaluateRequest
from app.dependencies import AppContainer, get_container
from app.evaluation.datasets.loader import load_evaluation_dataset
from app.evaluation.models import EvaluationReport

router = APIRouter(tags=["evaluation"])


@router.post(
    "/evaluate",
    response_model=EvaluationReport,
    summary="Evaluate retrieval modes against labelled queries",
    responses={400: {"description": "Evaluation dataset or parameters are invalid"}},
)
def evaluate(
    request: EvaluateRequest,
    container: AppContainer = Depends(get_container),
) -> EvaluationReport:
    """Compare semantic, BM25, hybrid and hybrid+reranked retrieval."""
    dataset = request.dataset
    if dataset is None:
        dataset = load_evaluation_dataset(container.settings.evaluation_dataset_path)
    return container.evaluation_service.evaluate(
        dataset,
        k_values=request.k_values,
        modes=request.modes,
    )
