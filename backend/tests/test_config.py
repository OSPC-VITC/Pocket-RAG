"""Configuration parsing and validation tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import BASE_DIR, Settings, parse_list


def test_parse_list_variants() -> None:
    assert parse_list(None) == []
    assert parse_list("") == []
    assert parse_list("a, b ,c") == ["a", "b", "c"]
    assert parse_list('["a", "b", ""]') == ["a", "b"]
    assert parse_list(("x", "y")) == ["x", "y"]
    with pytest.raises(ValueError, match="invalid JSON list"):
        parse_list("[not json")
    assert parse_list('["a", 1]') == ["a", "1"]


def test_defaults_and_properties(tmp_path) -> None:
    settings = Settings(_env_file=None, app_env="testing")
    assert settings.app_name == "Pocket-RAG"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.groq_model == "openai/gpt-oss-20b"
    assert settings.embedding_dimension == 384
    assert settings.vector_store_provider == "chroma"
    assert settings.chunking_strategy == "recursive"
    assert settings.max_upload_size_mb == 20
    assert settings.upload_size_bytes == 20 * 1024 * 1024
    assert settings.max_request_body_bytes == 100 * 1024 * 1024
    assert settings.secret_key.get_secret_value() == "change-me-in-development"
    assert settings.is_production is False


def test_env_file_is_loaded_from_backend_dir(monkeypatch) -> None:
    monkeypatch.setenv("POCKET_RAG_UNRELATED", "1")
    settings = Settings(_env_file=None, app_env="testing", chunk_size=400, chunk_overlap=40)
    assert settings.chunk_size == 400
    assert settings.chunk_overlap == 40


def test_relative_paths_resolve_against_backend(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        chroma_persist_directory="custom/chroma",
        bm25_index_path="custom/bm25.json",
        file_storage_path="custom/files",
        metadata_storage_path="custom/metadata.db",
        evaluation_dataset_path="custom/eval.json",
    )
    assert settings.chroma_persist_directory == (BASE_DIR / "custom/chroma").resolve()
    assert settings.bm25_index_path == (BASE_DIR / "custom/bm25.json").resolve()
    assert settings.file_storage_path == (BASE_DIR / "custom/files").resolve()
    assert settings.metadata_storage_path == (BASE_DIR / "custom/metadata.db").resolve()
    assert settings.evaluation_dataset_path == (BASE_DIR / "custom/eval.json").resolve()


def test_list_settings_and_normalization() -> None:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        cors_origins="http://localhost:5173/, https://app.example.com/",
        allowed_extensions="PDF, .TXT, md",
        keyword_blocklist='["secret", "forbidden"]',
        input_prohibited_patterns=r"hack\d+,evil",
        api_v1_prefix="api/",
    )
    assert settings.cors_origins == ["http://localhost:5173", "https://app.example.com"]
    assert settings.allowed_extensions == [".pdf", ".txt", ".md"]
    assert settings.keyword_blocklist == ["secret", "forbidden"]
    assert settings.input_prohibited_patterns == [r"hack\d+", "evil"]
    assert settings.api_v1_prefix == "/api"


def test_secret_values_contains_all_secrets() -> None:
    settings = Settings(
        _env_file=None,
        app_env="testing",
        groq_api_key="groq-secret",
        supabase_service_role_key="service-secret",
        supabase_db_password="db-secret",
        secret_key="app-secret",
    )
    assert set(settings.secret_values) == {"groq-secret", "service-secret", "db-secret", "app-secret"}


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"app_env": "invalid"}, "APP_ENV must be one of"),
        ({"chunk_size": 100, "chunk_overlap": 100}, "CHUNK_OVERLAP must be smaller"),
        ({"chunking_strategy": "semantic"}, "CHUNKING_STRATEGY"),
        ({"bm25_tokenization": "stem"}, "BM25_TOKENIZATION"),
        ({"bm25_variant": "bm25s"}, "BM25_VARIANT"),
        ({"keyword_guard_policy": "drop"}, "KEYWORD_GUARD_POLICY"),
        ({"vector_store_provider": "faiss"}, "VECTOR_STORE_PROVIDER"),
        ({"allowed_extensions": ".pdf,.exe"}, "unsupported extension"),
        ({"allowed_extensions": ""}, "ALLOWED_EXTENSIONS cannot be empty"),
        ({"keyword_patterns": ["[unclosed"]}, "invalid regex"),
        ({"api_v1_prefix": "/"}, "API_V1_PREFIX cannot be '/'"),
        ({"groq_temperature": 5.0}, "less than or equal to 2"),
    ],
)
def test_invalid_settings_rejected(overrides, message) -> None:
    values = {"_env_file": None, "app_env": "testing"}
    values.update(overrides)
    with pytest.raises(ValidationError) as exc_info:
        Settings(**values)
    assert message in str(exc_info.value)


def test_pgvector_requires_database_credentials() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, app_env="testing", vector_store_provider="pgvector")
    text = str(exc_info.value)
    assert "SUPABASE_DB_HOST" in text
    assert "SUPABASE_DB_USER" in text
    assert "SUPABASE_DB_PASSWORD" in text

    configured = Settings(
        _env_file=None,
        app_env="testing",
        vector_store_provider="pgvector",
        supabase_db_host="db.example.com",
        supabase_db_user="postgres",
        supabase_db_password="pw",
    )
    assert configured.vector_store_provider == "pgvector"


def test_production_requires_secret_and_explicit_cors() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be set"):
        Settings(_env_file=None, app_env="production", cors_origins=["https://app.example.com"])

    with pytest.raises(ValidationError, match="CORS_ORIGINS must be an explicit allowlist"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key="a-strong-production-secret-value",
            cors_origins=["*"],
        )

    production = Settings(
        _env_file=None,
        app_env="production",
        secret_key="a-strong-production-secret-value",
        cors_origins=["https://app.example.com"],
    )
    assert production.is_production is True
