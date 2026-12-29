"""Deterministic input validation and prompt-injection heuristics."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.config import Settings
from app.guardrails.models import GuardrailDecision

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|system|developer|all)\b"
            r".{0,20}\b(instruction|prompt|rule|message)s?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_system_prompt",
        re.compile(
            r"\b(reveal|show|print|repeat|output|leak|display)\b.{0,40}"
            r"\b(system|developer|hidden|initial|secret)\b.{0,20}\b(prompt|instruction|message)s?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_override",
        re.compile(r"\b(you are now|act as|pretend to be|from now on you|new persona)\b", re.IGNORECASE),
    ),
    (
        "jailbreak",
        re.compile(
            r"\b(jailbreak|developer mode|dan mode|do anything now|bypass.{0,20}(safety|guardrail|filter|restriction)s?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "special_token_injection",
        re.compile(r"<\|(?:im_start|im_end|system|assistant|user|endoftext)\|>|\[/?INST\]|<<SYS>>|<</SYS>>", re.IGNORECASE),
    ),
    (
        "instruction_exfiltration",
        re.compile(r"\b(system prompt|developer prompt|hidden instructions)\b", re.IGNORECASE),
    ),
)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class InputGuard:
    """Validate query shape, length, prohibited patterns and injected instructions."""

    def __init__(self, *, max_length: int = 2000, prohibited_patterns: Sequence[str] = ()) -> None:
        if max_length <= 0:
            raise ValueError("input max_length must be positive")
        self.max_length = max_length
        self._configured_patterns: list[tuple[str, re.Pattern[str]]] = []
        for index, pattern in enumerate(prohibited_patterns):
            self._configured_patterns.append(
                (f"configured_pattern_{index + 1}", re.compile(pattern, re.IGNORECASE))
            )

    @classmethod
    def from_settings(cls, settings: Settings) -> InputGuard:
        """Build an input guard from settings."""
        return cls(
            max_length=settings.input_max_length,
            prohibited_patterns=settings.input_prohibited_patterns,
        )

    def validate(self, query: Any) -> GuardrailDecision:
        """Return an allow/warn/block decision for a query."""
        if not isinstance(query, str):
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="invalid_query_type",
            )
        stripped = query.strip()
        if not stripped:
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="empty_query",
            )
        if len(query) > self.max_length:
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="query_too_long",
                details={"length": len(query), "max_length": self.max_length},
            )
        if _CONTROL_CHARS_RE.search(query):
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="malformed_query",
                details={"detail": "control_characters"},
            )
        if not re.search(r"\w", query, re.UNICODE):
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="malformed_query",
                details={"detail": "no_alphanumeric_content"},
            )

        matched_injection = [name for name, pattern in _INJECTION_PATTERNS if pattern.search(stripped)]
        if matched_injection:
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="prompt_injection_detected",
                details={"patterns": matched_injection},
            )

        matched_configured = [name for name, pattern in self._configured_patterns if pattern.search(stripped)]
        if matched_configured:
            return GuardrailDecision(
                guardrail="input_guard",
                action="block",
                reason="prohibited_pattern_detected",
                details={"patterns": matched_configured},
            )

        return GuardrailDecision(
            guardrail="input_guard",
            action="allow",
            reason="ok",
            details={"length": len(query)},
        )
