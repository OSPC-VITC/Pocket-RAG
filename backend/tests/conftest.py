"""Shared pytest fixtures for the Pocket-RAG backend test suite."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.helpers import (
    FakeEmbeddingProvider,
    FakeLLMProvider,
    FakeRerankerProvider,
    build_container,
    make_root,
    make_settings,
)


@pytest.fixture(scope="session")
def temp_root() -> Iterator[Path]:
    """Session-scoped temp directory; Chroma may hold Windows file handles at exit."""
    base = Path(tempfile.mkdtemp(prefix="pocket-rag-tests-"))
    yield base
    # Best effort: Chroma on Windows can keep files open; ignore cleanup failures.
    shutil.rmtree(base, ignore_errors=True)


@pytest.fixture
def case_root(temp_root: Path) -> Path:
    return make_root(temp_root)


@pytest.fixture
def settings(case_root: Path):
    return make_settings(case_root)


@pytest.fixture
def fake_embedding() -> FakeEmbeddingProvider:
    return FakeEmbeddingProvider(16)


@pytest.fixture
def fake_reranker() -> FakeRerankerProvider:
    return FakeRerankerProvider()


@pytest.fixture
def fake_llm() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture
def container(settings, fake_embedding, fake_reranker, fake_llm):
    built = build_container(
        settings,
        embedding=fake_embedding,
        reranker=fake_reranker,
        llm=fake_llm,
    )
    yield built
    built.close()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip opt-in real-service tests unless explicitly enabled."""
    skip_model = not os.environ.get("RUN_MODEL_TESTS")
    skip_postgres = not os.environ.get("RUN_POSTGRES_TESTS")
    for item in items:
        if skip_model and "requires_model" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="set RUN_MODEL_TESTS=1 to run real model tests"))
        if skip_postgres and "requires_postgres" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="set RUN_POSTGRES_TESTS=1 to run real PostgreSQL tests"))
