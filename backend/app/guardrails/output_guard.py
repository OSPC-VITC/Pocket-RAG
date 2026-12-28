"""Structured output validation, citation checking and safe fallback."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.generation.models import LLMAnswer
from app.guardrails.models import GuardrailDecision

FALLBACK_ANSWER = (
    "I could not produce a validated answer from the retrieved documents. "
    "Please rephrase the question or try again."
)
NO_CONTEXT_ANSWER = (
    "The available documents do not contain enough information to answer this question."
)


class OutputGuardResult(BaseModel):
    """Validated answer, its guard decision and citation diagnostics."""

    model_config = ConfigDict(extra="forbid")

    answer: LLMAnswer
    decision: GuardrailDecision
    fallback_used: bool = False
    valid_citations: list[str] = Field(default_factory=list)
    removed_citations: list[str] = Field(default_factory=list)


class OutputGuard:
    """Accept only grounded, schema-valid answers with known chunk citations."""

    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled = enabled

    def fallback(
        self,
        *,
        reason: str,
        answer_text: str = FALLBACK_ANSWER,
        insufficient_context: bool = True,
        removed_citations: Sequence[str] = (),
        details: dict | None = None,
    ) -> OutputGuardResult:
        """Build a deterministic fallback answer when generation cannot be trusted."""
        decision = GuardrailDecision(
            guardrail="output_guard",
            action="block",
            reason=reason,
            details={
                "fallback_used": True,
                "removed_citations": list(removed_citations),
                **(details or {}),
            },
        )
        return OutputGuardResult(
            answer=LLMAnswer(
                answer=answer_text,
                used_sources=[],
                insufficient_context=insufficient_context,
            ),
            decision=decision,
            fallback_used=True,
            valid_citations=[],
            removed_citations=list(removed_citations),
        )

    def validate_output(
        self,
        answer: LLMAnswer | None,
        allowed_chunk_ids: Sequence[str],
        *,
        parse_error: str | None = None,
    ) -> OutputGuardResult:
        """Validate a parsed answer against the allowed context chunk identifiers."""
        if not self.enabled:
            if answer is None:
                return self.fallback(reason=parse_error or "invalid_output")
            allowed = set(allowed_chunk_ids)
            allowed_valid = [source for source in answer.used_sources if source in allowed]
            allowed_unknown = [source for source in answer.used_sources if source not in allowed]
            cleaned = answer.model_copy(update={"used_sources": allowed_valid})
            return OutputGuardResult(
                answer=cleaned,
                decision=GuardrailDecision(
                    guardrail="output_guard",
                    action="allow",
                    reason="output_guard_disabled",
                    details={"valid_citations": len(allowed_valid), "removed_citations": allowed_unknown},
                ),
                fallback_used=False,
                valid_citations=allowed_valid,
                removed_citations=allowed_unknown,
            )

        if parse_error is not None or answer is None:
            return self.fallback(
                reason="invalid_or_unparseable_output",
                details={"parse_error": parse_error or "invalid_output"},
            )
        text = answer.answer.strip()
        if not text:
            return self.fallback(reason="empty_answer")
        if len(text) > 20000:
            return self.fallback(reason="answer_too_long", details={"length": len(text)})

        allowed = set(allowed_chunk_ids)
        valid: list[str] = []
        unknown: list[str] = []
        for source in answer.used_sources:
            if source in allowed:
                if source not in valid:
                    valid.append(source)
            else:
                unknown.append(source)

        if answer.used_sources and not valid:
            # The model cited only chunks that were never supplied to it.
            return self.fallback(
                reason="invalid_citations",
                removed_citations=unknown,
            )

        cleaned = answer.model_copy(
            update={"answer": text, "used_sources": valid, "insufficient_context": bool(answer.insufficient_context)}
        )
        if unknown:
            decision = GuardrailDecision(
                guardrail="output_guard",
                action="warn",
                reason="invalid_citations_removed",
                details={
                    "valid_citations": len(valid),
                    "removed_citations": unknown,
                },
            )
        else:
            decision = GuardrailDecision(
                guardrail="output_guard",
                action="allow",
                reason="ok",
                details={"valid_citations": len(valid)},
            )
        return OutputGuardResult(
            answer=cleaned,
            decision=decision,
            fallback_used=False,
            valid_citations=valid,
            removed_citations=unknown,
        )
