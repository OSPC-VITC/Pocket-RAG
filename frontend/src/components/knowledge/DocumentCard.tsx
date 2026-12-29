import { Eye, LoaderCircle, RotateCw, Trash2 } from "lucide-react"
import { useState } from "react"

import { DocumentStatus } from "@/components/knowledge/DocumentStatus"
import { ConfirmDialog } from "@/components/ui/ConfirmDialog"
import { fileTypeLabel, formatBytes, formatDate } from "@/lib/format"
import type { DocumentRecord } from "@/types/document"

export interface DocumentCardProps {
  document: DocumentRecord
  reindexing: boolean
  onView: (document: DocumentRecord) => void
  onReindex: (document: DocumentRecord) => void
  onDelete: (documentId: string) => Promise<boolean>
}

export function DocumentCard({
  document,
  reindexing,
  onView,
  onReindex,
  onDelete,
}: DocumentCardProps) {
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const handleDelete = async () => {
    if (deleting) return
    setDeleting(true)
    const ok = await onDelete(document.document_id)
    setDeleting(false)
    if (ok) setConfirmOpen(false)
  }

  const badge = fileTypeLabel(document.extension || document.file_type)
  const sheets =
    document.sheet_names.length > 0
      ? `${document.sheet_names.length} sheet${document.sheet_names.length === 1 ? "" : "s"}`
      : null
  const pages =
    typeof document.page_count === "number" && document.page_count > 0
      ? `${document.page_count} page${document.page_count === 1 ? "" : "s"}`
      : null

  return (
    <li className="doc-card">
      <span className="doc-card__icon" aria-hidden="true">
        {badge}
      </span>

      <div className="doc-card__main">
        <p className="doc-card__name">{document.filename}</p>
        <p className="doc-card__meta">
          <span>{formatBytes(document.size_bytes)}</span>
          <span>
            {document.chunk_count} chunk{document.chunk_count === 1 ? "" : "s"}
          </span>
          {pages ? <span>{pages}</span> : null}
          {sheets ? <span>{sheets}</span> : null}
          <span>Added {formatDate(document.upload_time)}</span>
        </p>
        <div className="doc-card__chips">
          <DocumentStatus status={document.status} />
        </div>
      </div>

      <div className="doc-card__actions">
        <button
          type="button"
          className="btn btn--ghost btn--sm"
          onClick={() => onView(document)}
          aria-label={`View details for ${document.filename}`}
        >
          <Eye className="size-4" aria-hidden="true" />
          Details
        </button>
        <button
          type="button"
          className="btn btn--ghost btn--sm"
          onClick={() => onReindex(document)}
          disabled={reindexing}
          aria-label={`Reindex ${document.filename}`}
        >
          {reindexing ? (
            <LoaderCircle className="size-4 spinner" aria-hidden="true" />
          ) : (
            <RotateCw className="size-4" aria-hidden="true" />
          )}
          {reindexing ? "Reindexing…" : "Reindex"}
        </button>
        <button
          type="button"
          className="btn btn--ghost btn--sm btn--danger-ghost"
          onClick={() => setConfirmOpen(true)}
          aria-label={`Delete ${document.filename}`}
        >
          <Trash2 className="size-4" aria-hidden="true" />
          Delete
        </button>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="Delete this document?"
        description={`“${document.filename}” will be permanently removed from this conversation's workspace. Its indexed chunks, keyword entries and stored file are deleted, and future answers will no longer cite it. This cannot be undone.`}
        confirmLabel="Delete document"
        busy={deleting}
        onConfirm={() => void handleDelete()}
      />
    </li>
  )
}
