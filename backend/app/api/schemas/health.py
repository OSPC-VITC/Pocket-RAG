"""Health and readiness response schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """Liveness payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    service: str
    version: str


class ComponentCheck(BaseModel):
    """Readiness check for one dependency."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    required: bool = True
    details: dict[str, Any] = Field(default_factory=dict)


class ReadinessResponse(BaseModel):
    """Readiness payload listing each dependency check."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    degraded: bool = False
    checks: dict[str, ComponentCheck] = Field(default_factory=dict)
