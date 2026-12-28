"""Generation domain models shared by providers, the guard and pipelines."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class TokenUsage(BaseModel):
    """Token counts reported by an LLM provider."""

    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMAnswer(BaseModel):
    """Structured answer schema requested from the LLM."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    used_sources: list[str] = Field(default_factory=list)
    insufficient_context: bool = False


class LLMCompletion(BaseModel):
    """Raw completion returned by an LLM provider."""

    model_config = ConfigDict(extra="forbid")

    content: str = ""
    model: str
    provider: str = "base"
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    attempts: int = 1
    finish_reason: str | None = None


class GenerationOutcome(BaseModel):
    """Parsed generation result, including parse failures instead of raising."""

    model_config = ConfigDict(extra="forbid")

    answer: LLMAnswer | None = None
    parsed: bool = False
    parse_error: str | None = None
    provider: str = "base"
    model: str = ""
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    attempts: int = 1
    finish_reason: str | None = None
