"""Shared fakes, fixtures helpers and document builders for backend tests."""

from __future__ import annotations

import io
import json
import math
import re
import tempfile
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from app.config import Settings
from app.dependencies import AppContainer
from app.embeddings.providers.base import EmbeddingProvider
from app.generation.models import LLMCompletion, TokenUsage
from app.generation.providers.base import LLMProvider
from app.reranking.providers.base import RerankerProvider
from app.vector_store.interfaces.vector_store import (
    VectorRecord,
    VectorSearchResult,
    VectorStore,
    normalize_filters,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class FakeEmbeddingProvider(EmbeddingProvider):
    """Deterministic hashed bag-of-words embedder for offline tests."""

    provider_name = "fake-embedding"

    def __init__(self, dimension: int = 16) -> None:
        self._dimension = dimension
        self.document_calls: list[list[str]] = []

    @property
    def model_name(self) -> str:
        return f"fake-embedding-{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        for token in _tokens(text):
            index = zlib.crc32(token.encode("utf-8")) % self._dimension
            vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        batch = list(texts)
        self.document_calls.append(batch)
        return [self._embed(text) for text in batch]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FakeRerankerProvider(RerankerProvider):
    """Scores candidates by token overlap with the query."""

    def __init__(self, model_name: str = "fake-reranker", *, fail: bool = False) -> None:
        self._model_name = model_name
        self.fail = fail

    @property
    def model_name(self) -> str:
        return self._model_name

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        if self.fail:
            raise RuntimeError("reranker exploded")
        query_tokens = set(_tokens(query))
        return [float(len(query_tokens & set(_tokens(text)))) for text in texts]


class FakeLLMProvider(LLMProvider):
    """Configurable fake chat provider that records requests."""

    provider_name = "fake-llm"

    def __init__(
        self,
        *,
        content: str | None = None,
        content_fn: Callable[[Sequence[dict[str, str]]], str] | None = None,
        configured: bool = True,
        model_name: str = "fake-model",
        error: Exception | None = None,
    ) -> None:
        self.content = content
        self.content_fn = content_fn
        self._configured = configured
        self._model_name = model_name
        self.error = error
        self.calls: list[dict[str, Any]] = []

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def configured(self) -> bool:
        return self._configured

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        json_mode: bool = True,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMCompletion:
        self.calls.append(
            {
                "messages": [dict(message) for message in messages],
                "json_mode": json_mode,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        if self.error is not None:
            raise self.error
        if self.content_fn is not None:
            content = self.content_fn(messages)
        elif self.content is not None:
            content = self.content
        else:
            user_content = messages[-1]["content"] if messages else ""
            chunk_ids = re.findall(r"^chunk_id:\s*(\S+)\s*$", user_content, flags=re.MULTILINE)
            content = json.dumps(
                {
                    "answer": "Grounded answer based on the supplied context.",
                    "used_sources": chunk_ids,
                    "insufficient_context": False,
                }
            )
        return LLMCompletion(
            content=content,
            model=self._model_name,
            provider=self.provider_name,
            usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            latency_ms=1.5,
            attempts=1,
            finish_reason="stop",
        )


class InMemoryVectorStore(VectorStore):
    """Minimal in-memory VectorStore used to prove provider independence."""

    provider_name = "in-memory"

    def __init__(self, *, fail: bool = False) -> None:
        self.collection_name = "memory"
        self.embedding_model = "fake-embedding-16"
        self.embedding_dimension = 16
        self.records: dict[str, VectorRecord] = {}
        self.fail = fail
        self.fail_on_add = False
        self._check_calls = 0

    def add_documents(self, records: Sequence[VectorRecord]) -> None:
        if self.fail or self.fail_on_add:
            raise RuntimeError("vector store write failed")
        for record in records:
            self.records[record.id] = record.model_copy(deep=True)

    def search(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchResult]:
        if self.fail:
            raise RuntimeError("vector store search failed")
        normalized = normalize_filters(filters)
        hits: list[VectorSearchResult] = []
        for record in self.records.values():
            if not _record_matches(record.metadata, normalized):
                continue
            score = _cosine(query_embedding, record.embedding)
            hits.append(
                VectorSearchResult(
                    id=record.id,
                    document=record.document,
                    metadata=dict(record.metadata),
                    score=score,
                )
            )
        hits.sort(key=lambda hit: (-hit.score, hit.id))
        return hits[:top_k]

    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict[str, Any] | None = None,
    ) -> int:
        if self.fail:
            raise RuntimeError("vector store delete failed")
        if ids is None and document_id is None and not filters:
            raise ValueError("delete_documents requires a selector")
        normalized = normalize_filters(filters)
        id_set = set(ids) if ids is not None else None
        to_delete = [
            chunk_id
            for chunk_id, record in self.records.items()
            if (id_set is None or chunk_id in id_set)
            and (document_id is None or record.metadata.get("document_id") == document_id)
            and _record_matches(record.metadata, normalized)
        ]
        for chunk_id in to_delete:
            del self.records[chunk_id]
        return len(to_delete)

    def get_document(self, chunk_id: str) -> VectorRecord | None:
        return self.records.get(chunk_id)

    def get_documents(
        self,
        document_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[VectorRecord]:
        records = [
            record.model_copy(deep=True)
            for record in self.records.values()
            if document_id is None or record.metadata.get("document_id") == document_id
        ]
        records.sort(key=lambda record: (int(record.metadata.get("chunk_index", 0)), record.id))
        records = records[offset:]
        if limit is not None:
            records = records[:limit]
        return records

    def collection_exists(self) -> bool:
        return True

    def create_collection(self, embedding_model: str, embedding_dimension: int) -> None:
        self.embedding_model = embedding_model
        self.embedding_dimension = embedding_dimension

    def health_check(self) -> bool:
        self._check_calls += 1
        return not self.fail

    def count(self) -> int:
        if self.fail:
            raise RuntimeError("vector store unavailable")
        return len(self.records)


def _record_matches(metadata: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    for key, condition in filters.items():
        if key not in metadata:
            return False
        value = metadata[key]
        if isinstance(condition, list):
            if value not in condition:
                return False
        elif isinstance(condition, dict):
            for operator, operand in condition.items():
                if operator == "$in" and value not in operand:
                    return False
                if operator == "$ne" and value == operand:
                    return False
                if operator == "$gte" and not value >= operand:
                    return False
                if operator == "$lte" and not value <= operand:
                    return False
                if operator == "$gt" and not value > operand:
                    return False
                if operator == "$lt" and not value < operand:
                    return False
        elif value != condition:
            return False
    return True


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def make_root(base: Path) -> Path:
    """Create a unique per-test directory that pytest does not try to delete."""
    return Path(tempfile.mkdtemp(prefix="case-", dir=str(base)))


def make_settings(root: Path, **overrides: Any) -> Settings:
    """Build isolated test settings rooted at ``root``."""
    values: dict[str, Any] = {
        "_env_file": None,
        "app_name": "Pocket-RAG-Test",
        "app_env": "testing",
        "embedding_dimension": 16,
        "embedding_model": "fake-embedding-16",
        "chroma_persist_directory": root / "chroma",
        "chroma_collection_name": "pocket_rag_test",
        "bm25_index_path": root / "bm25_index.json",
        "file_storage_path": root / "files",
        "metadata_storage_path": root / "metadata.db",
        "evaluation_dataset_path": root / "evaluation_dataset.json",
        "rate_limit_per_minute": 1000,
        "groq_api_key": "",
        "keyword_blocklist": [],
        "keyword_patterns": [],
        "input_prohibited_patterns": [],
    }
    values.update(overrides)
    return Settings(**values)


def build_container(
    settings: Settings,
    *,
    embedding: EmbeddingProvider | None = None,
    reranker: RerankerProvider | None = None,
    llm: LLMProvider | None = None,
    vector_store: VectorStore | None = None,
    bm25_index: Any | None = None,
    fake_llm: bool = True,
) -> AppContainer:
    """Build a container with fake providers by default."""
    resolved_llm = llm if llm is not None else (FakeLLMProvider() if fake_llm else None)
    return AppContainer.build(
        settings,
        embedding_provider=embedding or FakeEmbeddingProvider(settings.embedding_dimension),
        reranker_provider=reranker or FakeRerankerProvider(),
        llm_provider=resolved_llm,
        vector_store=vector_store,
        bm25_index=bm25_index,
    )


# --------------------------------------------------------------------- fixtures
def make_pdf(pages: Sequence[str]) -> bytes:
    import pymupdf

    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return bytes(data)


def make_docx() -> bytes:
    from docx import Document

    document = Document()
    document.core_properties.title = "Employee Handbook"
    document.core_properties.author = "People Team"
    document.add_heading("Leave Policy", level=1)
    document.add_paragraph("Employees receive twenty days of paid annual leave.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Leave type"
    table.cell(0, 1).text = "Days"
    table.cell(1, 0).text = "Annual"
    table.cell(1, 1).text = "20"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_xlsx() -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["region", "revenue"])
    sheet.append(["North", 100])
    sheet.append(["South", 200])
    second = workbook.create_sheet("Targets")
    second.append(["region", "target"])
    second.append(["North", 150])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def make_xls() -> bytes:
    import xlwt

    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Inventory")
    rows = [["item", "qty"], ["bolts", "12"], ["nuts", "30"]]
    for row_index, row in enumerate(rows):
        for col_index, value in enumerate(row):
            sheet.write(row_index, col_index, value)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def make_csv() -> bytes:
    return b"city,population\nParis,2100000\nLyon,520000\n"


def make_markdown() -> bytes:
    return (
        b"# Deployment Guide\n\n"
        b"## Rollback\n\n"
        b"Run the rollback script and verify the health endpoint.\n"
    )


def make_text() -> bytes:
    return b"Plain text notes about quarterly planning and budget review.\n"
