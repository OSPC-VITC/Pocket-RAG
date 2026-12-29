"""Stateless retrieval-augmented chat pipeline."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.config import Settings
from app.generation.generation_service import GenerationService
from app.guardrails.context_guard import ContextGuard, ContextGuardResult
from app.guardrails.input_guard import InputGuard
from app.guardrails.intent_guard import (
    MIXED_OUT_OF_SCOPE_MESSAGE,
    OUT_OF_SCOPE_MESSAGE,
    IntentGuard,
    IntentResult,
)
from app.guardrails.keyword_guard import KeywordGuard
from app.guardrails.models import GuardrailDecision
from app.guardrails.output_guard import NO_CONTEXT_ANSWER, OutputGuard
from app.observability.logging.logger import get_logger
from app.observability.monitoring.metrics import MetricsRegistry
from app.observability.tracing.tracer import Trace
from app.pipeline.models import ChatResult, Citation
from app.retrieval.models import RetrievalOutcome, RetrievedChunk
from app.retrieval.retrieval_service import RetrievalService
from app.utils.errors import GuardrailViolationError

logger = get_logger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")
SNIPPET_LENGTH = 300


def _snippet(text: str, max_length: int = SNIPPET_LENGTH) -> str:
    collapsed = _WHITESPACE_RE.sub(" ", text or "").strip()
    if len(collapsed) <= max_length:
        return collapsed
    return collapsed[: max_length - 3].rstrip() + "..."


def _citation_from_chunk(chunk: RetrievedChunk) -> Citation:
    metadata = chunk.metadata or {}
    filename = str(metadata.get("source_filename") or metadata.get("filename") or "unknown")
    title_value = metadata.get("title")
    page_value = metadata.get("page_number")
    page_number: int | None
    try:
        page_number = int(page_value) if page_value is not None else None
    except (TypeError, ValueError):
        page_number = None
    sheet_value = metadata.get("sheet_name")
    section_value = metadata.get("section")
    return Citation(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        filename=filename,
        title=str(title_value) if title_value is not None else None,
        page_number=page_number,
        sheet_name=str(sheet_value) if sheet_value is not None else None,
        section=str(section_value) if section_value is not None else None,
        snippet=_snippet(chunk.text),
    )


class RAGPipeline:
    """Run guardrails, retrieval, context budgeting, generation and output validation."""

    def __init__(
        self,
        *,
        settings: Settings,
        retrieval_service: RetrievalService,
        input_guard: InputGuard,
        keyword_guard: KeywordGuard,
        context_guard: ContextGuard,
        generation_service: GenerationService,
        output_guard: OutputGuard,
        intent_guard: IntentGuard | None = None,
        metrics: MetricsRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.retrieval_service = retrieval_service
        self.input_guard = input_guard
        self.intent_guard = intent_guard or IntentGuard()
        self.keyword_guard = keyword_guard
        self.context_guard = context_guard
        self.generation_service = generation_service
        self.output_guard = output_guard
        self.metrics = metrics

    def _increment(self, name: str, **labels: Any) -> None:
        if self.metrics is not None:
            self.metrics.increment(name, **labels)

    def _retrieval_metadata(self, outcome: RetrievalOutcome) -> dict[str, object]:
        return {
            "mode": outcome.mode,
            "reranked": outcome.reranked,
            "rerank_model": outcome.rerank_model,
            "rerank_error": outcome.rerank_error,
            "counts": outcome.counts,
            "timings_ms": outcome.timings_ms,
        }

    def _context_metadata(self, context_result: ContextGuardResult) -> dict[str, object]:
        return {
            "kept_count": len(context_result.contexts),
            "dropped_count": context_result.dropped_count,
            "dropped_reasons": context_result.dropped_reasons,
            "estimated_tokens": context_result.estimated_tokens,
            "truncated": context_result.truncated,
            "sanitized_count": context_result.sanitized_count,
        }

    def _citations(self, chunk_ids: Sequence[str], contexts: Sequence[RetrievedChunk]) -> list[Citation]:
        by_id = {chunk.chunk_id: chunk for chunk in contexts}
        citations: list[Citation] = []
        for chunk_id in chunk_ids:
            chunk = by_id.get(chunk_id)
            if chunk is not None:
                citations.append(_citation_from_chunk(chunk))
        return citations

    def _chat_conversation(
        self,
        query: str,
        trace: Trace,
        guard_decisions: list[GuardrailDecision],
        intent: IntentResult,
    ) -> ChatResult:
        """Answer a basic conversation turn through the LLM without retrieval."""
        with trace.span("generation"):
            generation_outcome = self.generation_service.generate_conversation(query)
        with trace.span("output_validation"):
            output_result = self.output_guard.validate_conversation_output(
                generation_outcome.answer,
                parse_error=generation_outcome.parse_error,
            )
        guard_decisions.append(output_result.decision)

        fallback: str | None = None
        if output_result.fallback_used:
            fallback = output_result.decision.reason
            self._increment("chat_fallbacks_total", reason="conversation_output_guard")

        generation_metadata = {
            "provider": generation_outcome.provider,
            "model": generation_outcome.model,
            "parsed": generation_outcome.parsed,
            "parse_error": generation_outcome.parse_error,
            "usage": generation_outcome.usage.model_dump(),
            "latency_ms": generation_outcome.latency_ms,
            "attempts": generation_outcome.attempts,
            "finish_reason": generation_outcome.finish_reason,
        }
        metadata = {
            "prompt_version": self.generation_service.system_guard.conversation_prompt_version,
            "intent": {"category": intent.category, "signals": intent.signals},
            "retrieval": None,
            "context": None,
            "generation": generation_metadata,
            "guardrails": [decision.model_dump() for decision in guard_decisions],
            "fallback": fallback,
            "trace": trace.to_dict(),
        }
        logger.info(
            "chat.completed",
            extra={
                "mode": "conversation",
                "intent": intent.category,
                "context_count": 0,
                "citation_count": 0,
                "fallback": fallback,
                "grounded": False,
                "total_ms": trace.duration_ms,
            },
        )
        return ChatResult(
            answer=output_result.answer.answer,
            citations=[],
            sources=[],
            insufficient_context=False,
            grounded=False,
            metadata=metadata,
        )

    def chat(
        self,
        query: str,
        *,
        mode: str = "hybrid",
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        rerank: bool | None = None,
        max_context_tokens: int | None = None,
    ) -> ChatResult:
        """Answer a single stateless question grounded in retrieved context."""
        trace = Trace("chat")
        guard_decisions: list[GuardrailDecision] = []
        self._increment("chat_requests_total")

        input_decision = self.input_guard.validate(query)
        guard_decisions.append(input_decision)
        if input_decision.blocked:
            self._increment("guardrail_blocks_total", guardrail="input_guard")
            raise GuardrailViolationError(
                "The query was blocked by the input guardrail.",
                guardrail="input_guard",
                reason=input_decision.reason,
            )

        keyword_decision = self.keyword_guard.check(query, stage="input")
        guard_decisions.append(keyword_decision)
        if keyword_decision.blocked:
            self._increment("guardrail_blocks_total", guardrail="keyword_guard")
            raise GuardrailViolationError(
                "The query was blocked by the keyword guardrail.",
                guardrail="keyword_guard",
                reason=keyword_decision.reason,
            )

        intent = self.intent_guard.classify(query)
        if not intent.allowed:
            self._increment("guardrail_blocks_total", guardrail="intent_guard")
            logger.info(
                "chat.blocked",
                extra={
                    "guardrail": "intent_guard",
                    "reason": "out_of_scope_query",
                    "intent": intent.category,
                    "signals": intent.signals,
                },
            )
            message = (
                MIXED_OUT_OF_SCOPE_MESSAGE
                if intent.conversational_parts
                else OUT_OF_SCOPE_MESSAGE
            )
            raise GuardrailViolationError(
                message,
                guardrail="input_guard",
                reason="out_of_scope_query",
            )

        if intent.category == "basic_conversation":
            return self._chat_conversation(query, trace, guard_decisions, intent)

        with trace.span("retrieval"):
            retrieval_outcome = self.retrieval_service.retrieve(
                query, mode=mode, top_k=top_k, filters=filters, rerank=rerank
            )

        with trace.span("context_validation") as span_attributes:
            context_result = self.context_guard.validate_context(
                retrieval_outcome.results, max_tokens=max_context_tokens
            )
            span_attributes["kept_count"] = len(context_result.contexts)
            span_attributes["dropped_count"] = context_result.dropped_count
        guard_decisions.append(context_result.decision)

        if context_result.decision.blocked:
            self._increment("chat_fallbacks_total", reason="no_relevant_context")
            self._increment("chat_no_context_total")
            logger.info(
                "chat.completed",
                extra={
                    "mode": retrieval_outcome.mode,
                    "fallback": "no_relevant_context",
                    "result_count": len(retrieval_outcome.results),
                    "total_ms": trace.duration_ms,
                },
            )
            return ChatResult(
                answer=NO_CONTEXT_ANSWER,
                citations=[],
                sources=[],
                insufficient_context=True,
                grounded=False,
                metadata={
                    "prompt_version": self.generation_service.system_guard.prompt_version,
                    "intent": {"category": intent.category, "signals": intent.signals},
                    "retrieval": self._retrieval_metadata(retrieval_outcome),
                    "context": self._context_metadata(context_result),
                    "generation": None,
                    "guardrails": [decision.model_dump() for decision in guard_decisions],
                    "fallback": "no_relevant_context",
                    "trace": trace.to_dict(),
                },
            )

        with trace.span("generation"):
            generation_outcome = self.generation_service.generate(query, context_result.contexts)

        with trace.span("output_validation"):
            output_result = self.output_guard.validate_output(
                generation_outcome.answer,
                [chunk.chunk_id for chunk in context_result.contexts],
                parse_error=generation_outcome.parse_error,
            )
        guard_decisions.append(output_result.decision)

        citations = self._citations(output_result.valid_citations, context_result.contexts)
        insufficient = bool(output_result.answer.insufficient_context)
        grounded = (
            not output_result.fallback_used
            and not insufficient
            and bool(citations)
            and not output_result.decision.blocked
        )
        fallback: str | None = None
        if output_result.fallback_used:
            fallback = output_result.decision.reason
            self._increment("chat_fallbacks_total", reason="output_guard")

        generation_metadata = {
            "provider": generation_outcome.provider,
            "model": generation_outcome.model,
            "parsed": generation_outcome.parsed,
            "parse_error": generation_outcome.parse_error,
            "usage": generation_outcome.usage.model_dump(),
            "latency_ms": generation_outcome.latency_ms,
            "attempts": generation_outcome.attempts,
            "finish_reason": generation_outcome.finish_reason,
        }
        metadata = {
            "prompt_version": self.generation_service.system_guard.prompt_version,
            "intent": {"category": intent.category, "signals": intent.signals},
            "retrieval": self._retrieval_metadata(retrieval_outcome),
            "context": self._context_metadata(context_result),
            "generation": generation_metadata,
            "guardrails": [decision.model_dump() for decision in guard_decisions],
            "fallback": fallback,
            "trace": trace.to_dict(),
        }
        logger.info(
            "chat.completed",
            extra={
                "mode": retrieval_outcome.mode,
                "reranked": retrieval_outcome.reranked,
                "context_count": len(context_result.contexts),
                "citation_count": len(citations),
                "fallback": fallback,
                "grounded": grounded,
                "total_ms": trace.duration_ms,
            },
        )
        return ChatResult(
            answer=output_result.answer.answer,
            citations=citations,
            sources=list(context_result.contexts),
            insufficient_context=insufficient,
            grounded=grounded,
            metadata=metadata,
        )
