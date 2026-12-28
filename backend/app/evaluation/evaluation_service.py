"""Retrieval evaluation service comparing semantic, BM25, hybrid and reranked modes."""

from __future__ import annotations

from collections.abc import Sequence

from app.config import Settings
from app.evaluation.datasets.models import EvaluationDataset, EvaluationQuery
from app.evaluation.metrics import ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank
from app.evaluation.models import EvaluationReport, ModeEvaluation, QueryEvaluation
from app.observability.logging.logger import get_logger
from app.retrieval.retrieval_service import RetrievalService
from app.utils.errors import EvaluationError
from app.utils.identifiers import utc_now_iso

logger = get_logger(__name__)

EVALUATION_MODES: dict[str, tuple[str, bool]] = {
    "semantic": ("semantic", False),
    "bm25": ("bm25", False),
    "hybrid": ("hybrid", False),
    "hybrid_reranked": ("hybrid", True),
}
DEFAULT_MODES: tuple[str, ...] = ("semantic", "bm25", "hybrid", "hybrid_reranked")
MAX_K_VALUES = 10


def _average(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 6)


class EvaluationService:
    """Run labelled queries against each retrieval mode and aggregate metrics."""

    def __init__(self, settings: Settings, retrieval_service: RetrievalService) -> None:
        self.settings = settings
        self.retrieval_service = retrieval_service

    def _resolve_k_values(self, k_values: Sequence[int] | None) -> list[int]:
        raw = list(k_values) if k_values else [self.settings.evaluation_top_k]
        if not raw:
            raise EvaluationError("k_values cannot be empty.")
        if len(raw) > MAX_K_VALUES:
            raise EvaluationError(f"At most {MAX_K_VALUES} k values can be evaluated at once.")
        resolved: list[int] = []
        for value in raw:
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value > 200:
                raise EvaluationError("Each k value must be an integer between 1 and 200.")
            if value not in resolved:
                resolved.append(value)
        return sorted(resolved)

    def _resolve_modes(self, modes: Sequence[str] | None) -> list[str]:
        if modes is None:
            return list(DEFAULT_MODES)
        resolved: list[str] = []
        for mode in modes:
            key = str(mode).strip().lower()
            if key not in EVALUATION_MODES:
                raise EvaluationError(
                    f"Unsupported evaluation mode '{mode}'. Use one of: {', '.join(EVALUATION_MODES)}."
                )
            if key not in resolved:
                resolved.append(key)
        if not resolved:
            raise EvaluationError("At least one evaluation mode is required.")
        return resolved

    def _evaluate_query(
        self,
        query: EvaluationQuery,
        *,
        base_mode: str,
        rerank: bool,
        max_k: int,
        k_values: Sequence[int],
    ) -> QueryEvaluation:
        outcome = self.retrieval_service.retrieve(
            query.query,
            mode=base_mode,
            top_k=max_k,
            filters=query.filters,
            rerank=rerank,
        )
        retrieved_ids = [result.chunk_id for result in outcome.results]
        relevance = query.relevance_map
        relevant_ids = [chunk_id for chunk_id, grade in relevance.items() if grade > 0]
        metrics: dict[str, dict[str, float]] = {}
        for k in k_values:
            metrics[str(k)] = {
                "mrr": round(reciprocal_rank(relevant_ids, retrieved_ids, k), 6),
                "precision": round(precision_at_k(relevant_ids, retrieved_ids, k), 6),
                "recall": round(recall_at_k(relevant_ids, retrieved_ids, k), 6),
                "ndcg": round(ndcg_at_k(relevance, retrieved_ids, k), 6),
            }
        return QueryEvaluation(
            query_id=query.query_id,
            query=query.query,
            relevant_count=len(relevant_ids),
            relevance=relevance,
            retrieved_ids=retrieved_ids,
            metrics=metrics,
            reranked=outcome.reranked,
            timings_ms=outcome.timings_ms,
        )

    def evaluate(
        self,
        dataset: EvaluationDataset,
        *,
        k_values: Sequence[int] | None = None,
        modes: Sequence[str] | None = None,
    ) -> EvaluationReport:
        """Evaluate all requested modes and return a serializable report."""
        if not dataset.queries:
            raise EvaluationError("Evaluation dataset contains no queries.")
        resolved_k = self._resolve_k_values(k_values)
        resolved_modes = self._resolve_modes(modes)
        max_k = max(resolved_k)

        mode_results: dict[str, ModeEvaluation] = {}
        for mode_name in resolved_modes:
            base_mode, rerank = EVALUATION_MODES[mode_name]
            query_results: list[QueryEvaluation] = []
            for query in dataset.queries:
                query_results.append(
                    self._evaluate_query(
                        query,
                        base_mode=base_mode,
                        rerank=rerank,
                        max_k=max_k,
                        k_values=resolved_k,
                    )
                )
            averaged: dict[str, dict[str, float]] = {}
            for k in resolved_k:
                key = str(k)
                averaged[key] = {
                    metric: _average([result.metrics[key][metric] for result in query_results])
                    for metric in ("mrr", "precision", "recall", "ndcg")
                }
            mode_results[mode_name] = ModeEvaluation(
                mode=mode_name,
                reranked=bool(query_results and query_results[0].reranked),
                query_count=len(query_results),
                metrics=averaged,
                queries=query_results,
            )

        logger.info(
            "evaluation.completed",
            extra={
                "dataset_name": dataset.name,
                "query_count": len(dataset.queries),
                "k_values": resolved_k,
                "modes": resolved_modes,
            },
        )
        return EvaluationReport(
            dataset_name=dataset.name,
            k_values=resolved_k,
            modes=mode_results,
            generated_at=utc_now_iso(),
            settings={
                "retrieval_score_threshold": self.settings.retrieval_score_threshold,
                "rrf_k": self.settings.rrf_k,
                "reranker_enabled": self.settings.reranker_enabled,
                "reranker_model": self.settings.reranker_model,
                "semantic_top_k": self.settings.semantic_top_k,
                "bm25_top_k": self.settings.bm25_top_k,
                "hybrid_top_k": self.settings.hybrid_top_k,
                "evaluation_top_k": self.settings.evaluation_top_k,
            },
        )
