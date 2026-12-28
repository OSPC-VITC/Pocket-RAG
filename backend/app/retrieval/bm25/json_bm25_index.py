"""Persistent JSON-file BM25 index built with rank-bm25."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.observability.logging.logger import get_logger
from app.retrieval.bm25.bm25_index import BM25Document, BM25Index
from app.retrieval.bm25.tokenizer import tokenize
from app.retrieval.models import RetrievedChunk
from app.utils.errors import BM25IndexError

logger = get_logger(__name__)

INDEX_VERSION = 1


def _matches_filters(metadata: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    for key, condition in filters.items():
        if key not in metadata:
            return False
        value = metadata[key]
        if isinstance(condition, (list, tuple)):
            if value not in condition:
                return False
        elif isinstance(condition, dict):
            for operator, operand in condition.items():
                try:
                    if operator == "$ne" and not value != operand:
                        return False
                    if operator == "$in" and value not in operand:
                        return False
                    if operator == "$gte" and not value >= operand:
                        return False
                    if operator == "$lte" and not value <= operand:
                        return False
                    if operator == "$gt" and not value > operand:
                        return False
                    if operator == "$lt" and not value < operand:
                        return False
                except TypeError:
                    return False
        elif value != condition:
            return False
    return True


class JsonFileBM25Index(BM25Index):
    """Persist the BM25 corpus as JSON and rebuild the rank-bm25 index on change.

    The file is reloaded whenever its mtime/size changes, so separate service
    components (or restarted processes) observe persisted updates.
    """

    def __init__(
        self,
        path: Path,
        *,
        tokenization: str = "simple",
        k1: float = 1.5,
        b: float = 0.75,
        variant: str = "okapi",
    ) -> None:
        if variant.lower() not in {"okapi", "plus", "l"}:
            raise ValueError("BM25 variant must be okapi, plus or l")
        if tokenization not in {"simple", "whitespace"}:
            raise ValueError("BM25 tokenization must be simple or whitespace")
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.tokenization = tokenization
        self.k1 = float(k1)
        self.b = float(b)
        self.variant = variant.lower()
        self._lock = threading.RLock()
        self._signature: tuple[int, int] | None = None
        self._documents: dict[str, BM25Document] = {}
        self._bm25: Any | None = None
        self._bm25_docs: list[BM25Document] = []

    def _file_signature(self) -> tuple[int, int] | None:
        try:
            stat = self.path.stat()
            return (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            return None

    def _read_file(self) -> dict[str, BM25Document]:
        signature = self._file_signature()
        if signature is None:
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as exc:
            raise BM25IndexError(f"Persistent BM25 index file is unreadable or corrupted: {type(exc).__name__}") from exc
        if not isinstance(raw, dict) or not isinstance(raw.get("documents"), list):
            raise BM25IndexError("Persistent BM25 index file has an invalid structure.")
        documents: dict[str, BM25Document] = {}
        for item in raw["documents"]:
            try:
                doc = BM25Document.model_validate(item)
            except Exception as exc:
                raise BM25IndexError("Persistent BM25 index contains an invalid document entry.") from exc
            documents[doc.chunk_id] = doc
        return documents

    def _refresh(self) -> dict[str, BM25Document]:
        signature = self._file_signature()
        if signature != self._signature:
            documents = self._read_file()
            self._documents = documents
            self._signature = signature
            self._bm25 = None
            self._bm25_docs = []
        return self._documents

    def _write_file(self, documents: dict[str, BM25Document]) -> None:
        payload = {
            "version": INDEX_VERSION,
            "params": {
                "tokenization": self.tokenization,
                "k1": self.k1,
                "b": self.b,
                "variant": self.variant,
            },
            "documents": [
                {
                    "chunk_id": doc.chunk_id,
                    "document_id": doc.document_id,
                    "text": doc.text,
                    "metadata": doc.metadata,
                }
                for doc in sorted(documents.values(), key=lambda item: (item.document_id, item.chunk_id))
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="bm25-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except Exception as exc:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise BM25IndexError(f"Failed to persist BM25 index: {type(exc).__name__}") from exc
        self._signature = self._file_signature()

    def _build_bm25(self, documents: Sequence[BM25Document]) -> tuple[Any | None, list[BM25Document]]:
        indexed: list[BM25Document] = []
        corpus: list[list[str]] = []
        for doc in documents:
            tokens = tokenize(doc.text, self.tokenization)
            if not tokens:
                continue
            indexed.append(doc)
            corpus.append(tokens)
        if not corpus:
            return None, []
        try:
            from rank_bm25 import BM25L, BM25Okapi, BM25Plus
        except Exception as exc:  # pragma: no cover - dependency is pinned
            raise BM25IndexError("rank-bm25 is not installed.") from exc
        variant_cls = {"okapi": BM25Okapi, "plus": BM25Plus, "l": BM25L}[self.variant]
        try:
            bm25 = variant_cls(corpus, k1=self.k1, b=self.b)
        except Exception as exc:
            raise BM25IndexError(f"Failed to build BM25 index: {type(exc).__name__}") from exc
        return bm25, indexed

    def _get_bm25(self) -> tuple[Any | None, list[BM25Document]]:
        if self._bm25 is None:
            ordered = sorted(self._documents.values(), key=lambda item: (item.document_id, item.chunk_id))
            self._bm25, self._bm25_docs = self._build_bm25(ordered)
        return self._bm25, self._bm25_docs

    def add_documents(self, documents: Sequence[BM25Document]) -> None:
        """Upsert documents and atomically persist the corpus."""
        if not documents:
            return
        with self._lock:
            current = dict(self._refresh())
            for doc in documents:
                current[doc.chunk_id] = doc
            self._write_file(current)
            self._documents = current
            self._bm25 = None
            self._bm25_docs = []
        logger.info(
            "bm25.index_updated",
            extra={"operation": "add", "document_count": len(documents), "corpus_size": len(current)},
        )

    def delete_documents(
        self,
        ids: Sequence[str] | None = None,
        document_id: str | None = None,
        filters: dict | None = None,
    ) -> int:
        """Delete matching documents and persist the change."""
        if ids is None and document_id is None and not filters:
            raise BM25IndexError("delete_documents requires ids, document_id, or filters.", status_code=400)
        with self._lock:
            current = dict(self._refresh())
            to_remove: list[str] = []
            id_set = set(str(item) for item in ids) if ids is not None else None
            for chunk_id, doc in current.items():
                if id_set is not None and chunk_id not in id_set:
                    continue
                if document_id is not None and doc.document_id != document_id:
                    continue
                if not _matches_filters(doc.metadata, filters):
                    continue
                to_remove.append(chunk_id)
            for chunk_id in to_remove:
                del current[chunk_id]
            if to_remove:
                self._write_file(current)
                self._documents = current
                self._bm25 = None
                self._bm25_docs = []
        if to_remove:
            logger.info(
                "bm25.index_updated",
                extra={"operation": "delete", "removed": len(to_remove), "corpus_size": len(current)},
            )
        return len(to_remove)

    def rebuild(self, documents: Sequence[BM25Document]) -> None:
        """Replace the persistent corpus entirely."""
        replacement = {doc.chunk_id: doc for doc in documents}
        with self._lock:
            self._write_file(replacement)
            self._documents = replacement
            self._bm25 = None
            self._bm25_docs = []
        logger.info("bm25.index_rebuilt", extra={"corpus_size": len(replacement)})

    def search(self, query: str, top_k: int = 10, filters: dict | None = None) -> list[RetrievedChunk]:
        """Rank documents by BM25 score."""
        if top_k <= 0:
            return []
        query_tokens = tokenize(query, self.tokenization)
        if not query_tokens:
            return []
        with self._lock:
            self._refresh()
            try:
                bm25, indexed_docs = self._get_bm25()
            except BM25IndexError:
                raise
            except Exception as exc:
                raise BM25IndexError(f"BM25 search failed: {type(exc).__name__}") from exc
            if bm25 is None or not indexed_docs:
                return []
            try:
                scores = [float(score) for score in bm25.get_scores(query_tokens)]
            except Exception as exc:
                raise BM25IndexError(f"BM25 scoring failed: {type(exc).__name__}") from exc
            scored: list[tuple[float, BM25Document]] = []
            for score, doc in zip(scores, indexed_docs, strict=True):
                if score <= 0.0:
                    continue
                if not _matches_filters(doc.metadata, filters):
                    continue
                scored.append((score, doc))
        scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
        results: list[RetrievedChunk] = []
        for rank, (score, doc) in enumerate(scored[:top_k], start=1):
            results.append(
                RetrievedChunk(
                    chunk_id=doc.chunk_id,
                    document_id=doc.document_id,
                    text=doc.text,
                    metadata=dict(doc.metadata),
                    score=score,
                    source="bm25",
                    bm25_score=score,
                    ranks={"bm25": rank},
                    scores={"bm25": score},
                )
            )
        logger.info(
            "bm25.search_completed",
            extra={"top_k": top_k, "result_count": len(results), "corpus_size": len(indexed_docs)},
        )
        return results

    def get_documents(self, document_id: str | None = None) -> list[BM25Document]:
        """Return a snapshot of indexed documents."""
        with self._lock:
            docs = list(self._refresh().values())
        if document_id is not None:
            docs = [doc for doc in docs if doc.document_id == document_id]
        docs.sort(key=lambda item: (int(item.metadata.get("chunk_index", 0)), item.chunk_id))
        return docs

    def count(self) -> int:
        """Return the number of documents in the persistent corpus."""
        with self._lock:
            return len(self._refresh())

    def health_check(self) -> bool:
        """Validate that the index file can be parsed and its directory written."""
        try:
            with self._lock:
                self._refresh()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            return os.access(self.path.parent, os.W_OK)
        except Exception:
            return False
