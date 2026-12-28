"""Configurable keyword and regex guard with block/warn/allow policies."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.config import Settings
from app.guardrails.models import GuardrailDecision
from app.utils.errors import ConfigurationError

KeywordPolicy = Literal["block", "warn", "allow"]


class KeywordRule(BaseModel):
    """A keyword or regular-expression rule with a policy."""

    model_config = ConfigDict(extra="forbid")

    keyword: str | None = None
    pattern: str | None = None
    policy: KeywordPolicy = "block"
    label: str | None = None

    @model_validator(mode="after")
    def _validate_rule(self) -> KeywordRule:
        if not self.keyword and not self.pattern:
            raise ValueError("A keyword rule requires 'keyword' or 'pattern'")
        if self.keyword and self.pattern:
            raise ValueError("A keyword rule accepts either 'keyword' or 'pattern', not both")
        if self.pattern:
            try:
                re.compile(self.pattern, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"Invalid keyword pattern: {exc}") from exc
        return self


class _CompiledRule:
    def __init__(self, rule: KeywordRule) -> None:
        self.rule = rule
        self._regex: re.Pattern[str] | None = None
        if rule.keyword:
            self._regex = re.compile(re.escape(rule.keyword), re.IGNORECASE)
        elif rule.pattern:
            self._regex = re.compile(rule.pattern, re.IGNORECASE)

    def matches(self, text: str) -> bool:
        return bool(self._regex and self._regex.search(text))


class KeywordGuard:
    """Case-insensitive keyword/pattern detection with independent testability."""

    def __init__(
        self,
        *,
        keywords: Sequence[str] = (),
        patterns: Sequence[str] = (),
        policy: KeywordPolicy = "block",
        rules: Sequence[KeywordRule] = (),
    ) -> None:
        self.policy: KeywordPolicy = policy
        self._compiled: list[_CompiledRule] = []
        for keyword in keywords:
            cleaned = str(keyword).strip()
            if cleaned:
                self._compiled.append(_CompiledRule(KeywordRule(keyword=cleaned, policy=policy)))
        for pattern in patterns:
            try:
                rule = KeywordRule(pattern=str(pattern), policy=policy)
            except Exception as exc:
                raise ConfigurationError(f"Invalid keyword pattern configured: {exc}") from exc
            self._compiled.append(_CompiledRule(rule))
        for rule in rules:
            self._compiled.append(_CompiledRule(rule))

    @classmethod
    def from_settings(cls, settings: Settings) -> KeywordGuard:
        """Build a keyword guard from environment configuration."""
        if not settings.keyword_guard_enabled:
            return cls(keywords=(), patterns=(), policy=settings.keyword_guard_policy)  # type: ignore[arg-type]
        return cls(
            keywords=settings.keyword_blocklist,
            patterns=settings.keyword_patterns,
            policy=settings.keyword_guard_policy,  # type: ignore[arg-type]
        )

    @property
    def rule_count(self) -> int:
        """Number of configured rules."""
        return len(self._compiled)

    def check(self, text: str, *, stage: str = "input") -> GuardrailDecision:
        """Evaluate text and return the strongest matching policy."""
        if not isinstance(text, str) or not text:
            return GuardrailDecision(guardrail="keyword_guard", action="allow", reason="empty_text")
        matches: list[dict[str, str]] = []
        for compiled in self._compiled:
            if compiled.matches(text):
                rule = compiled.rule
                matches.append(
                    {
                        "type": "keyword" if rule.keyword else "pattern",
                        "value": rule.keyword or rule.pattern or "",
                        "label": rule.label or "",
                        "policy": rule.policy,
                    }
                )
        if not matches:
            return GuardrailDecision(
                guardrail="keyword_guard",
                action="allow",
                reason="no_match",
                details={"stage": stage, "rule_count": len(self._compiled)},
            )
        policies = {match["policy"] for match in matches}
        if "block" in policies:
            action: KeywordPolicy = "block"
            reason = "prohibited_keyword_detected"
        elif "warn" in policies:
            action = "warn"
            reason = "warn_keyword_detected"
        else:
            action = "allow"
            reason = "allowed_keyword_detected"
        return GuardrailDecision(
            guardrail="keyword_guard",
            action=action,
            reason=reason,
            details={
                "stage": stage,
                "matched_count": len(matches),
                "matches": matches,
                "policy": action,
            },
        )
