"""Generation service: prompt assembly, provider call and JSON parsing."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from app.generation.models import GenerationOutcome, LLMAnswer
from app.generation.providers.base import LLMProvider
from app.guardrails.system_guard import SystemGuard
from app.observability.logging.logger import get_logger
from app.retrieval.models import RetrievedChunk
from app.utils.errors import GenerationError

logger = get_logger(__name__)

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.IGNORECASE | re.DOTALL)


def parse_answer_json(content: str) -> tuple[LLMAnswer | None, str | None]:
    """Parse and validate the structured JSON answer from raw model output."""
    text = (content or "").strip()
    if not text:
        return None, "empty_response"
    fenced = _FENCE_RE.match(text)
    if fenced:
        text = fenced.group(1).strip()
    # Some models wrap the JSON object in short prose despite instructions.
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None, "invalid_json"
    if not isinstance(payload, dict):
        return None, "json_not_object"
    try:
        answer = LLMAnswer.model_validate(payload)
    except Exception:
        return None, "invalid_answer_schema"
    if not answer.answer or not answer.answer.strip():
        return None, "empty_answer"
    # De-duplicate citations while preserving order; keep strings only.
    cleaned: list[str] = []
    for source in answer.used_sources:
        source = str(source).strip()
        if source and source not in cleaned:
            cleaned.append(source)
    answer = answer.model_copy(update={"used_sources": cleaned, "answer": answer.answer.strip()})
    return answer, None


class GenerationService:
    """Generate grounded answers from retrieved context through an LLM provider."""

    def __init__(self, provider: LLMProvider, *, system_guard: SystemGuard | None = None) -> None:
        self.provider = provider
        self.system_guard = system_guard or SystemGuard()

    def _complete(self, messages: Sequence[dict[str, str]]) -> GenerationOutcome:
        """Call the provider and parse its JSON response without raising on bad output."""
        completion = self.provider.complete(messages, json_mode=True)
        answer, parse_error = parse_answer_json(completion.content)
        if parse_error is not None:
            logger.warning(
                "generation.output_unparseable",
                extra={
                    "provider": completion.provider,
                    "model_name": completion.model,
                    "parse_error": parse_error,
                    "attempts": completion.attempts,
                },
            )
        if parse_error is None and answer is not None:
            return GenerationOutcome(
                answer=answer,
                parsed=True,
                provider=completion.provider,
                model=completion.model,
                usage=completion.usage,
                latency_ms=completion.latency_ms,
                attempts=completion.attempts,
                finish_reason=completion.finish_reason,
            )
        return GenerationOutcome(
            answer=None,
            parsed=False,
            parse_error=parse_error,
            provider=completion.provider,
            model=completion.model,
            usage=completion.usage,
            latency_ms=completion.latency_ms,
            attempts=completion.attempts,
            finish_reason=completion.finish_reason,
        )

    def generate(self, query: str, contexts: Sequence[RetrievedChunk]) -> GenerationOutcome:
        """Generate a grounded answer from retrieved document context."""
        messages = self.system_guard.assemble_messages(query, contexts)
        return self._complete(messages)

    def generate_conversation(self, query: str) -> GenerationOutcome:
        """Generate a restricted conversational reply without document retrieval."""
        messages = self.system_guard.assemble_conversation_messages(query)
        return self._complete(messages)

    def close(self) -> None:
        """Release provider resources."""
        try:
            self.provider.close()
        except GenerationError:
            pass
