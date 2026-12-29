"""SQLite-backed persistent document metadata storage."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.storage.models import DocumentRecord
from app.utils.errors import DuplicateDocumentError
from app.utils.serialization import to_jsonable


class MetadataStorage:
    """Persist document metadata in a local SQLite database.

    Every operation opens a short-lived connection so multiple application
    instances can share the same database file.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 30000")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self._connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    upload_time TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    page_count INTEGER,
                    sheet_names_json TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'indexed',
                    metadata_json TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_upload_time ON documents(upload_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON documents(content_hash)")

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> DocumentRecord:
        return DocumentRecord(
            document_id=row["document_id"],
            filename=row["filename"],
            file_type=row["file_type"],
            extension=row["extension"],
            content_hash=row["content_hash"],
            size_bytes=row["size_bytes"],
            upload_time=row["upload_time"],
            updated_at=row["updated_at"],
            page_count=row["page_count"],
            sheet_names=json.loads(row["sheet_names_json"] or "[]"),
            chunk_count=row["chunk_count"],
            status=row["status"],
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    def save_document(self, record: DocumentRecord) -> None:
        """Insert a new document metadata record."""
        try:
            with self._connection() as conn:
                conn.execute(
                    """
                    INSERT INTO documents (
                        document_id, filename, file_type, extension, content_hash,
                        size_bytes, upload_time, updated_at, page_count, sheet_names_json,
                        chunk_count, status, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.document_id,
                        record.filename,
                        record.file_type,
                        record.extension,
                        record.content_hash,
                        record.size_bytes,
                        record.upload_time,
                        record.updated_at,
                        record.page_count,
                        json.dumps(to_jsonable(record.sheet_names)),
                        record.chunk_count,
                        record.status,
                        json.dumps(to_jsonable(record.metadata), ensure_ascii=False),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateDocumentError(
                "A document with identical content already exists.",
                document_id=record.document_id,
            ) from exc

    def get_document(self, document_id: str) -> DocumentRecord | None:
        """Fetch a document record by id."""
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
        return self._row_to_record(row) if row else None

    def find_by_content_hash(self, content_hash: str) -> DocumentRecord | None:
        """Find a document record by its content hash."""
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE content_hash = ?", (content_hash,)).fetchone()
        return self._row_to_record(row) if row else None

    def list_documents(
        self,
        limit: int = 50,
        offset: int = 0,
        workspace_id: str | None = None,
    ) -> tuple[list[DocumentRecord], int]:
        """Return a page of document records and the total count.

        When ``workspace_id`` is given, only records whose metadata carries that
        ``workspace_id`` are counted and returned.
        """
        where = ""
        params: list[object] = []
        if workspace_id is not None:
            where = " WHERE json_extract(metadata_json, '$.workspace_id') = ?"
            params.append(workspace_id)
        with self._connection() as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM documents{where}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"SELECT * FROM documents{where} "
                "ORDER BY upload_time DESC, document_id ASC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
        return [self._row_to_record(row) for row in rows], total

    def update_document(self, record: DocumentRecord) -> bool:
        """Update mutable metadata fields of an existing document record."""
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE documents SET
                    filename = ?, file_type = ?, extension = ?, content_hash = ?,
                    size_bytes = ?, upload_time = ?, updated_at = ?, page_count = ?,
                    sheet_names_json = ?, chunk_count = ?, status = ?, metadata_json = ?
                WHERE document_id = ?
                """,
                (
                    record.filename,
                    record.file_type,
                    record.extension,
                    record.content_hash,
                    record.size_bytes,
                    record.upload_time,
                    record.updated_at,
                    record.page_count,
                    json.dumps(to_jsonable(record.sheet_names)),
                    record.chunk_count,
                    record.status,
                    json.dumps(to_jsonable(record.metadata), ensure_ascii=False),
                    record.document_id,
                ),
            )
            return cursor.rowcount > 0

    def delete_document(self, document_id: str) -> bool:
        """Delete a document metadata record."""
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
            return cursor.rowcount > 0

    def count(self) -> int:
        """Return the number of stored documents."""
        with self._connection() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])

    def health_check(self) -> bool:
        """Verify the metadata database is readable and writable."""
        try:
            with self._connection() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False
