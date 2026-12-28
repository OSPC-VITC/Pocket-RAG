"""Retrieval service orchestrating semantic, BM25, hybrid fusion and reranking."""

from __future__ import annotations

import time
from typing import Any

from app.config import Settings
from app.observability.logging.logger import get_logger
from app.observability.monitoring.metrics import MetricsRegistry
from app.reranking.reranker_service import RerankerService
from app.retrieval.bm25.bm25_index import BM25Index
from app.retrieval.bm25.bm25_retriever import BM25Retriever
from app.retrieval.hybrid.hybrid_retriever import HybridRetriever
from app.retrieval.models import RetrievalOutcome
from app.retrieval.semantic.semantic_retriever import SemanticRetriever
from app.utils.errors import AppError, RetrievalError

logger = get_logger(__name__)

VALID_MODES = {"hybrid", "semantic", "bm25"}


class RetrievalService:
    """Provider-agnostic retrieval orchestration (never imports a vector DB)."""

    def __init__(
        self,
        *,
        settings: Settings,
        semantic_retriever: SemanticRetriever,
        bm25_retriever: BM25Retriever,
        hybrid_retriever: HybridRetriever,
        reranker_service: RerankerService,
        metrics: MetricsRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.semantic_retriever = semantic_retriever
        self.bm25_retriever = bm25_retriever
        self.hybrid_retriever = hybrid_retriever
        self.reranker_service = reranker_service
        self.metrics = metrics

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        embedding_service: Any,
        vector_store: Any,
        bm25_index: BM25Index,
        reranker_service: RerankerService,
        metrics: MetricsRegistry | None = None,
    ) -> RetrievalService:
        """Wire retrievers from interfaces and settings."""
        semantic = SemanticRetriever(
            embedding_service,
            vector_store,
            score_threshold=settings.retrieval_score_threshold,
        )
        bm25 = BM25Retriever(bm25_index)
        hybrid = HybridRetriever(semantic, bm25, rrf_k=settings.rrf_k)
        return cls(
            settings=settings,
            semantic_retriever=semantic,
            bm25_retriever=bm25,
            hybrid_retriever=hybrid,
            reranker_service=reranker_service,
            metrics=metrics,
        )

    def _default_top_k(self, mode: str) -> int:
        if mode == "semantic":
            return self.settings.semantic_top_k
        if mode == "bm25":
            return self.settings.bm25_top_k
        return self.settings.hybrid_top_k

    def retrieve(
        self,
        query: str,
        *,
        mode: str = "hybrid",
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        rerank: bool | None = None,
    ) -> RetrievalOutcome:
        """Execute retrieval in the requested mode with optional reranking."""
        if not isinstance(query, str) or not query.strip():
            raise RetrievalError("Query must be a non-empty string.", code="invalid_query", status_code=400)
        normalized_mode = mode.strip().lower()
        if normalized_mode not in VALID_MODES:
            raise RetrievalError(
                f"Unsupported retrieval mode '{mode}'. Use hybrid, semantic or bm25.",
                code="invalid_retrieval_mode",
                status_code=400,
            )
        final_k = top_k if top_k is not None else self._default_top_k(normalized_mode)
        if final_k <= 0 or final_k > 200:
            raise RetrievalError("top_k must be between 1 and 200.", code="invalid_top_k", status_code=400)

        should_rerank = self.settings.reranker_enabled if rerank is None else rerank
        rerank_active = bool(should_rerank and self.reranker_service.enabled)
        candidate_pool = max(final_k, self.settings.reranker_top_k) if rerank_active else final_k

        started_all = time.perf_counter()
        timings: dict[str, float] = {}
        counts: dict[str, int] = {}
        try:
            if normalized_mode == "semantic":
                started = time.perf_counter()
                candidates = self.semantic_retriever.retrieve(
                    query, top_k=candidate_pool, filters=filters
                )
                timings["retrieval_ms"] = round((time.perf_counter() - started) * 1000, 3)
                counts["semantic"] = len(candidates)
                counts["fused"] = len(candidates)
            elif normalized_mode == "bm25":
                started = time.perf_counter()
                candidates = self.bm25_retriever.retrieve(
                    query, top_k=candidate_pool, filters=filters
                )
                timings["retrieval_ms"] = round((time.perf_counter() - started) * 1000, 3)
                counts["bm25"] = len(candidates)
                counts["fused"] = len(candidates)
            else:
                semantic_k = max(self.settings.semantic_top_k, candidate_pool)
                bm25_k = max(self.settings.bm25_top_k, candidate_pool)
                hybrid_outcome = self.hybrid_retriever.retrieve(
                    query,
                    top_k=candidate_pool,
                    filters=filters,
                    semantic_top_k=semantic_k,
                    bm25_top_k=bm25_k,
                )
                candidates = hybrid_outcome.results
                counts["semantic"] = hybrid_outcome.semantic_count
                counts["bm25"] = hybrid_outcome.bm25_count
                counts["fused"] = hybrid_outcome.fused_count
                timings.update(hybrid_outcome.timings_ms)

            reranked = False
            rerank_model: str | None = None
            rerank_error: str | None = None
            if rerank_active:
                rerank_outcome = self.reranker_service.rerank(query, candidates, top_k=final_k)
                results = rerank_outcome.results
                reranked = rerank_outcome.reranked
                rerank_model = rerank_outcome.model_name
                rerank_error = rerank_outcome.error
                timings["rerank_ms"] = rerank_outcome.latency_ms
            else:
                results = [candidate.model_copy(deep=True) for candidate in candidates[:final_k]]
        except AppError as exc:
            logger.warning(
                "retrieval.failed",
                extra={"mode": normalized_mode, "error_code": exc.code, "error_type": type(exc).__name__},
            )
            raise
        except Exception as exc:
            logger.exception("retrieval.failed", extra={"mode": normalized_mode, "error_type": type(exc).__name__})
            raise RetrievalError(f"Retrieval failed: {type(exc).__name__}") from exc

        total_ms = round((time.perf_counter() - started_all) * 1000, 3)
        timings["total_ms"] = total_ms
        counts["final"] = len(results)
        if self.metrics is not None:
            self.metrics.observe("retrieval_latency_ms", total_ms, mode=normalized_mode)
            self.metrics.increment("retrieval_requests_total", mode=normalized_mode)
            if counts.get("final", 0):
                self.metrics.increment("retrieval_nonempty_results_total", mode=normalized_mode)
            else:
                self.metrics.increment("retrieval_empty_results_total", mode=normalized_mode)
        logger.info(
            "retrieval.completed",
            extra={
                "mode": normalized_mode,
                "top_k": final_k,
                "candidate_pool": candidate_pool,
                "counts": counts,
                "reranked": reranked,
                "rerank_error": rerank_error,
                "timings_ms": timings,
            },
        )
        return RetrievalOutcome(
            query=query,
            mode=normalized_mode,
            results=results,
            reranked=reranked,
            rerank_model=rerank_model,
            rerank_error=rerank_error,
            counts=counts,
            timings_ms=timings,
        )
