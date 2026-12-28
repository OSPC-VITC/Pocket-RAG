"""Retrieved context validation, threshold filtering and size budgeting."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings
from app.guardrails.models import GuardrailAction, GuardrailDecision
from app.guardrails.system_guard import SystemGuard
from app.retrieval.models import RetrievedChunk
from app.utils.serialization import estimate_tokens


class ContextGuardResult(BaseModel):
    """Filtered contexts ready for prompt construction."""

    model_config = ConfigDict(extra="forbid")

    decision: GuardrailDecision
    contexts: list[RetrievedChunk] = Field(default_factory=list)
    dropped_count: int = 0
    dropped_reasons: dict[str, int] = Field(default_factory=dict)
    estimated_tokens: int = 0
    truncated: bool = False
    sanitized_count: int = 0


class ContextGuard:
    """Reject empty/irrelevant context and bound the prompt context size."""

    def __init__(
        self,
        *,
        max_tokens: int = 3000,
        score_threshold: float = 0.0,
        system_guard: SystemGuard | None = None,
        token_estimator: Callable[[str], int] = estimate_tokens,
    ) -> None:
        if max_tokens <= 0:
            raise ValueError("context max_tokens must be positive")
        self.max_tokens = max_tokens
        self.score_threshold = score_threshold
        self.system_guard = system_guard or SystemGuard()
        self._estimate = token_estimator

    @classmethod
    def from_settings(cls, settings: Settings, system_guard: SystemGuard | None = None) -> ContextGuard:
        """Create a context guard from settings."""
        return cls(
            max_tokens=settings.context_max_tokens,
            score_threshold=settings.retrieval_score_threshold,
            system_guard=system_guard,
        )

    def validate_context(
        self,
        candidates: Sequence[RetrievedChunk],
        *,
        max_tokens: int | None = None,
        score_threshold: float | None = None,
    ) -> ContextGuardResult:
        """Filter, sanitize, deduplicate and budget candidate contexts."""
        budget = max_tokens if max_tokens is not None else self.max_tokens
        threshold = score_threshold if score_threshold is not None else self.score_threshold
        dropped: dict[str, int] = {}

        def drop(reason: str) -> None:
            dropped[reason] = dropped.get(reason, 0) + 1

        if not candidates:
            return ContextGuardResult(
                decision=GuardrailDecision(
                    guardrail="context_guard",
                    action="block",
                    reason="no_retrieved_context",
                ),
                contexts=[],
                dropped_count=0,
            )

        seen_ids: set[str] = set()
        prepared: list[RetrievedChunk] = []
        sanitized_count = 0
        for candidate in candidates:
            if not candidate.chunk_id or not candidate.text or not candidate.text.strip():
                drop("empty_context")
                continue
            if candidate.chunk_id in seen_ids:
                drop("duplicate_context")
                continue
            if candidate.semantic_score is not None and candidate.semantic_score < threshold:
                drop("below_relevance_threshold")
                continue
            seen_ids.add(candidate.chunk_id)
            sanitized_text = self.system_guard.sanitize_untrusted_text(candidate.text)
            if not sanitized_text:
                drop("empty_after_sanitization")
                continue
            if sanitized_text != candidate.text.strip():
                sanitized_count += 1
            copied = candidate.model_copy(deep=True)
            copied.text = sanitized_text
            prepared.append(copied)

        kept: list[RetrievedChunk] = []
        used_tokens = 0
        truncated = False
        for candidate in prepared:
            remaining = budget - used_tokens
            if remaining <= 0:
                drop("context_budget_exceeded")
                continue
            tokens = self._estimate(candidate.text)
            if tokens <= remaining:
                kept.append(candidate)
                used_tokens += tokens
                continue
            if not kept:
                max_chars = max(1, remaining * 4)
                truncated_text = candidate.text[:max_chars].rstrip()
                if truncated_text:
                    copied = candidate.model_copy(deep=True)
                    copied.text = truncated_text
                    kept.append(copied)
                    truncated = True
                    used_tokens += self._estimate(truncated_text)
                else:
                    drop("context_budget_exceeded")
            else:
                truncated = True
                drop("context_budget_exceeded")

        dropped_count = sum(dropped.values())
        if not kept:
            return ContextGuardResult(
                decision=GuardrailDecision(
                    guardrail="context_guard",
                    action="block",
                    reason="no_relevant_context",
                    details={"dropped": dropped, "score_threshold": threshold},
                ),
                contexts=[],
                dropped_count=dropped_count,
                dropped_reasons=dropped,
                estimated_tokens=0,
                sanitized_count=sanitized_count,
            )

        action: GuardrailAction = "warn" if (dropped_count or truncated or sanitized_count) else "allow"
        reason = "context_filtered" if action == "warn" else "ok"
        return ContextGuardResult(
            decision=GuardrailDecision(
                guardrail="context_guard",
                action=action,
                reason=reason,
                details={
                    "kept_count": len(kept),
                    "dropped": dropped,
                    "estimated_tokens": used_tokens,
                    "max_tokens": budget,
                    "truncated": truncated,
                    "sanitized_count": sanitized_count,
                    "score_threshold": threshold,
                },
            ),
            contexts=kept,
            dropped_count=dropped_count,
            dropped_reasons=dropped,
            estimated_tokens=used_tokens,
            truncated=truncated,
            sanitized_count=sanitized_count,
        )
