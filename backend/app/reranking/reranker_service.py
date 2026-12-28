"""Reranking service with fail-open behaviour and score provenance."""

from __future__ import annotations

import time
from collections.abc import Sequence

from pydantic import BaseModel, Field

from app.config import Settings
from app.observability.logging.logger import get_logger
from app.observability.monitoring.metrics import MetricsRegistry
from app.reranking.providers.base import RerankerProvider
from app.reranking.providers.cross_encoder import CrossEncoderRerankerProvider
from app.retrieval.models import RetrievedChunk
from app.utils.errors import RerankError

logger = get_logger(__name__)


class RerankOutcome(BaseModel):
    """Reranked results and metadata about the reranking pass."""

    results: list[RetrievedChunk] = Field(default_factory=list)
    reranked: bool = False
    model_name: str | None = None
    error: str | None = None
    latency_ms: float = 0.0


class RerankerService:
    """Rerank candidate chunks using a replaceable cross-encoder provider."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        provider: RerankerProvider | None = None,
        top_k: int = 5,
        fail_open: bool = True,
        metrics: MetricsRegistry | None = None,
    ) -> None:
        if enabled and provider is None:
            raise ValueError("A reranker provider is required when reranking is enabled")
        self.enabled = enabled
        self.provider = provider
        self.top_k = top_k
        self.fail_open = fail_open
        self.metrics = metrics

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        provider: RerankerProvider | None = None,
        metrics: MetricsRegistry | None = None,
    ) -> RerankerService:
        """Build a reranker service from settings."""
        if not settings.reranker_enabled:
            return cls(enabled=False, provider=None, top_k=settings.reranker_top_k, metrics=metrics)
        reranker_provider = provider or CrossEncoderRerankerProvider(
            settings.reranker_model, device=settings.reranker_device
        )
        return cls(
            enabled=True,
            provider=reranker_provider,
            top_k=settings.reranker_top_k,
            metrics=metrics,
        )

    def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedChunk],
        *,
        top_k: int | None = None,
    ) -> RerankOutcome:
        """Score and reorder candidate chunks, preserving original rank/score data."""
        limit = top_k or self.top_k
        ordered_candidates = list(candidates)
        if not ordered_candidates:
            return RerankOutcome(results=[], reranked=False, model_name=self.model_name)
        if not self.enabled or self.provider is None:
            return RerankOutcome(
                results=self._clone_limited(ordered_candidates, limit),
                reranked=False,
                model_name=self.model_name,
            )

        started = time.perf_counter()
        try:
            scores = self.provider.score(query, [candidate.text for candidate in ordered_candidates])
            if len(scores) != len(ordered_candidates):
                raise RerankError(
                    f"Reranker returned {len(scores)} scores for {len(ordered_candidates)} candidates."
                )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - started) * 1000, 3)
            error_name = type(exc).__name__
            logger.warning(
                "reranking.failed",
                extra={"model_name": self.model_name, "error_type": error_name, "duration_ms": latency_ms},
            )
            if self.metrics is not None:
                self.metrics.increment("reranking_failures_total")
            if not self.fail_open:
                raise RerankError(f"Reranking failed: {error_name}") from exc
            return RerankOutcome(
                results=self._clone_limited(ordered_candidates, limit),
                reranked=False,
                model_name=self.model_name,
                error=f"reranker_unavailable: {error_name}",
                latency_ms=latency_ms,
            )

        scored: list[tuple[float, int, RetrievedChunk]] = []
        for index, (candidate, score) in enumerate(zip(ordered_candidates, scores, strict=True)):
            updated = candidate.model_copy(deep=True)
            updated.rerank_score = float(score)
            updated.score = float(score)
            updated.scores = {**updated.scores, "rerank": float(score)}
            scored.append((float(score), index, updated))
        scored.sort(key=lambda item: (-item[0], item[1]))
        selected: list[RetrievedChunk] = []
        for rank, (_, _, chunk) in enumerate(scored[:limit], start=1):
            chunk.ranks = {**chunk.ranks, "rerank": rank}
            selected.append(chunk)
        latency_ms = round((time.perf_counter() - started) * 1000, 3)
        if self.metrics is not None:
            self.metrics.observe("reranking_latency_ms", latency_ms)
        logger.info(
            "reranking.completed",
            extra={
                "model_name": self.model_name,
                "candidate_count": len(ordered_candidates),
                "result_count": len(selected),
                "duration_ms": latency_ms,
            },
        )
        return RerankOutcome(
            results=selected,
            reranked=True,
            model_name=self.model_name,
            latency_ms=latency_ms,
        )

    @property
    def model_name(self) -> str | None:
        """Configured reranker model name when enabled."""
        if not self.enabled or self.provider is None:
            return None
        return self.provider.model_name

    @staticmethod
    def _clone_limited(candidates: Sequence[RetrievedChunk], limit: int) -> list[RetrievedChunk]:
        return [candidate.model_copy(deep=True) for candidate in candidates[: max(0, limit)]]
