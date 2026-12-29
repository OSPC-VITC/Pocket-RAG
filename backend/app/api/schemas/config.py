"""Public, non-secret runtime configuration exposed to the frontend."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PublicConfigResponse(BaseModel):
    """Client-facing limits and capabilities derived from backend settings."""

    model_config = ConfigDict(extra="forbid")

    service: str
    version: str
    api_v1_prefix: str
    max_upload_size_mb: int
    max_upload_size_bytes: int
    allowed_extensions: list[str]
    max_batch_files: int
    max_query_length: int
    max_context_tokens: int
    retrieval_modes: list[str]
    reranker_enabled: bool
    streaming_supported: bool = False
    session_history_supported: bool = False
    workspace_scoping_supported: bool = True
