"""Embedding domain models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingModelInfo(BaseModel):
    """Identity of the embedding model and dimension used by a collection."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model_name: str
    dimension: int = Field(gt=0)
