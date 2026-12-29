"""Shared guardrail decision models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

GuardrailAction = Literal["allow", "warn", "block"]


class GuardrailDecision(BaseModel):
    """Result of a single deterministic guardrail check."""

    model_config = ConfigDict(extra="forbid")

    guardrail: str
    action: GuardrailAction = "allow"
    reason: str = "ok"
    details: dict[str, Any] = Field(default_factory=dict)

    @property
    def blocked(self) -> bool:
        """Whether the guardrail blocks the request."""
        return self.action == "block"
