"""Application configuration loaded and validated through pydantic-settings."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
DEV_SECRET = "change-me-in-development"
SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt", ".md", ".markdown", ".csv", ".xlsx", ".xls")


def parse_list(value: Any) -> list[str]:
    """Parse a comma-separated string or JSON array into a list of strings."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON list: {exc}") from exc
        if not isinstance(parsed, list):
            raise ValueError("expected a JSON array")
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [part.strip() for part in text.split(",") if part.strip()]


def _resolve_path(value: Any) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


def _compile_patterns(patterns: list[str], field_name: str) -> list[str]:
    for pattern in patterns:
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"{field_name} contains an invalid regex {pattern!r}: {exc}") from exc
    return patterns


class Settings(BaseSettings):
    """All environment-driven settings for the backend."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # A. Application
    app_name: str = "Pocket-RAG"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: SecretStr = SecretStr(DEV_SECRET)
    log_level: str = "INFO"
    log_json: bool = False
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # B. Groq
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    groq_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    groq_max_tokens: int = Field(default=1024, gt=0)
    groq_timeout: float = Field(default=30.0, gt=0)
    groq_max_retries: int = Field(default=2, ge=0, le=10)
    groq_retry_backoff_seconds: float = Field(default=0.5, ge=0)
    groq_structured_output: bool = True

    # C. Embeddings
    embedding_provider: str = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    embedding_batch_size: int = Field(default=32, gt=0)
    embedding_dimension: int = Field(default=384, gt=0)

    # D. Vector database
    vector_store_provider: str = "chroma"
    chroma_persist_directory: Path = Path("./chroma_data")
    chroma_collection_name: str = "pocket_rag"
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_db_host: str = ""
    supabase_db_port: int = Field(default=5432, gt=0, le=65535)
    supabase_db_name: str = "postgres"
    supabase_db_user: str = ""
    supabase_db_password: SecretStr = SecretStr("")
    pgvector_collection_name: str = "pocket_rag_pg"

    # E. Chunking
    chunking_strategy: str = "recursive"
    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=150, ge=0)

    # F. Retrieval
    semantic_top_k: int = Field(default=10, gt=0, le=200)
    bm25_top_k: int = Field(default=10, gt=0, le=200)
    hybrid_top_k: int = Field(default=10, gt=0, le=200)
    rrf_k: int = Field(default=60, gt=0)
    reranker_enabled: bool = True
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_device: str = "cpu"
    reranker_top_k: int = Field(default=5, gt=0, le=100)
    retrieval_score_threshold: float = 0.0

    # G. Guardrails
    input_max_length: int = Field(default=2000, gt=0)
    keyword_guard_enabled: bool = True
    keyword_blocklist: Annotated[list[str], NoDecode] = Field(default_factory=list)
    keyword_patterns: Annotated[list[str], NoDecode] = Field(default_factory=list)
    keyword_guard_policy: str = "block"
    input_prohibited_patterns: Annotated[list[str], NoDecode] = Field(default_factory=list)
    context_max_tokens: int = Field(default=3000, gt=0)
    output_guard_enabled: bool = True

    # H. Ingestion
    max_upload_size_mb: int = Field(default=20, gt=0)
    allowed_extensions: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(SUPPORTED_EXTENSIONS)
    )
    duplicate_detection_enabled: bool = True
    max_pdf_pages: int = Field(default=500, gt=0)
    max_table_rows: int = Field(default=50000, gt=0)
    max_sheets_per_workbook: int = Field(default=50, gt=0)
    max_docx_blocks: int = Field(default=100000, gt=0)

    # I. BM25
    bm25_index_path: Path = Path("./data/bm25_index.json")
    bm25_tokenization: str = "simple"
    bm25_k1: float = Field(default=1.5, ge=0)
    bm25_b: float = Field(default=0.75, ge=0.0, le=1.0)
    bm25_variant: str = "okapi"

    # J. Evaluation
    evaluation_top_k: int = Field(default=5, gt=0, le=100)
    evaluation_dataset_path: Path = Path("./evaluation/datasets/evaluation_dataset.json")

    # K. Storage
    file_storage_path: Path = Path("./data/files")
    metadata_storage_path: Path = Path("./data/metadata.db")

    # L. Operational limits (optional, safe defaults)
    rate_limit_per_minute: int = Field(default=120, ge=0)
    max_request_body_mb: int = Field(default=100, gt=0)

    @field_validator(
        "cors_origins",
        "keyword_blocklist",
        "keyword_patterns",
        "input_prohibited_patterns",
        "allowed_extensions",
        mode="before",
    )
    @classmethod
    def _parse_lists(cls, value: Any) -> list[str]:
        return parse_list(value)

    @field_validator("allowed_extensions", mode="after")
    @classmethod
    def _normalize_extensions(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for ext in value:
            ext = ext.strip().lower()
            if not ext.startswith("."):
                ext = "." + ext
            if ext not in SUPPORTED_EXTENSIONS:
                raise ValueError(f"unsupported extension in ALLOWED_EXTENSIONS: {ext}")
            normalized.append(ext)
        if not normalized:
            raise ValueError("ALLOWED_EXTENSIONS cannot be empty")
        return normalized

    @field_validator("keyword_patterns", "input_prohibited_patterns", mode="after")
    @classmethod
    def _validate_patterns(cls, value: list[str], info: Any) -> list[str]:
        return _compile_patterns(value, str(info.field_name).upper())

    @field_validator(
        "chroma_persist_directory",
        "bm25_index_path",
        "evaluation_dataset_path",
        "file_storage_path",
        "metadata_storage_path",
        mode="after",
    )
    @classmethod
    def _resolve_paths(cls, value: Path) -> Path:
        return _resolve_path(value)

    @field_validator("api_v1_prefix", mode="after")
    @classmethod
    def _normalize_prefix(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("API_V1_PREFIX cannot be empty")
        if not value.startswith("/"):
            value = "/" + value
        normalized = value.rstrip("/")
        if not normalized:
            raise ValueError("API_V1_PREFIX cannot be '/'")
        return normalized

    @field_validator("cors_origins", mode="after")
    @classmethod
    def _normalize_cors(cls, value: list[str]) -> list[str]:
        return [origin.rstrip("/") for origin in value if origin.strip()]

    @model_validator(mode="after")
    def _validate_consistency(self) -> Settings:
        env = self.app_env.lower()
        if env not in {"development", "testing", "staging", "production"}:
            raise ValueError("APP_ENV must be one of development, testing, staging, production")
        if env == "production":
            if self.secret_key.get_secret_value() in {"", DEV_SECRET}:
                raise ValueError("SECRET_KEY must be set to a strong value in production")
            if "*" in self.cors_origins:
                raise ValueError("CORS_ORIGINS must be an explicit allowlist in production")

        if self.chunking_strategy.lower() not in {"recursive", "fixed"}:
            raise ValueError("CHUNKING_STRATEGY must be 'recursive' or 'fixed'")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")

        if self.bm25_tokenization.lower() not in {"simple", "whitespace"}:
            raise ValueError("BM25_TOKENIZATION must be 'simple' or 'whitespace'")
        if self.bm25_variant.lower() not in {"okapi", "plus", "l"}:
            raise ValueError("BM25_VARIANT must be 'okapi', 'plus' or 'l'")
        if self.keyword_guard_policy.lower() not in {"block", "warn", "allow"}:
            raise ValueError("KEYWORD_GUARD_POLICY must be 'block', 'warn' or 'allow'")

        provider = self.vector_store_provider.lower()
        if provider not in {"chroma", "pgvector"}:
            raise ValueError("VECTOR_STORE_PROVIDER must be 'chroma' or 'pgvector'")
        if provider == "pgvector":
            missing = [
                name
                for name, value in (
                    ("SUPABASE_DB_HOST", self.supabase_db_host),
                    ("SUPABASE_DB_USER", self.supabase_db_user),
                    ("SUPABASE_DB_PASSWORD", self.supabase_db_password.get_secret_value()),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    "VECTOR_STORE_PROVIDER=pgvector requires database credentials: " + ", ".join(missing)
                )

        if self.api_v1_prefix == "/":
            raise ValueError("API_V1_PREFIX cannot be '/'")
        return self

    @property
    def upload_size_bytes(self) -> int:
        """Maximum upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_request_body_bytes(self) -> int:
        """Maximum HTTP request body size in bytes."""
        return self.max_request_body_mb * 1024 * 1024

    @property
    def secret_values(self) -> list[str]:
        """Secret values that must be redacted from logs."""
        return [
            self.groq_api_key.get_secret_value(),
            self.supabase_service_role_key.get_secret_value(),
            self.supabase_db_password.get_secret_value(),
            self.secret_key.get_secret_value(),
        ]

    @property
    def is_production(self) -> bool:
        """Whether the app runs with production settings."""
        return self.app_env.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()
