import { LoaderCircle, RotateCw, X } from "lucide-react"
import { Dialog } from "radix-ui"
import { useId } from "react"

import { DocumentStatus } from "@/components/knowledge/DocumentStatus"
import { formatBytes, formatDateTime } from "@/lib/format"
import type { DocumentRecord } from "@/types/document"

export interface DocumentDetailsDialogProps {
  document: DocumentRecord | null
  onOpenChange: (open: boolean) => void
  onReindex: (document: DocumentRecord) => void
  reindexing: boolean
}

function workspaceLabel(metadata: Record<string, unknown>): string {
  const value = metadata.workspace_id
  return typeof value === "string" && value.trim() ? value : "Not recorded"
}

/** Read-only metadata inspector for a single document. */
export function DocumentDetailsDialog({
  document,
  onOpenChange,
  onReindex,
  reindexing,
}: DocumentDetailsDialogProps) {
  const titleId = useId()

  return (
    <Dialog.Root open={document !== null} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content
          className="dialog-content dialog-content--wide"
          aria-labelledby={titleId}
          aria-describedby={undefined}
        >
          {document ? (
            <>
              <div className="dialog-head">
                <div className="min-w-0">
                  <p className="context-panel__eyebrow">Document details</p>
                  <Dialog.Title id={titleId} className="dialog-title break-words">
                    {document.filename}
                  </Dialog.Title>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <DocumentStatus status={document.status} />
                    <span className="text-xs text-paper-dim">
                      {formatBytes(document.size_bytes)} ·{" "}
                      {document.chunk_count} chunk{document.chunk_count === 1 ? "" : "s"}
                    </span>
                  </div>
                </div>
                <Dialog.Close asChild>
                  <button
                    type="button"
                    className="icon-btn icon-btn--sm"
                    aria-label="Close document details"
                  >
                    <X className="size-4" aria-hidden="true" />
                  </button>
                </Dialog.Close>
              </div>

              <div className="dialog-body">
                <dl className="detail-grid">
                  <div className="detail-row">
                    <dt className="detail-key">Document ID</dt>
                    <dd className="detail-value font-mono text-[0.74rem]">
                      {document.document_id}
                    </dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Workspace</dt>
                    <dd className="detail-value break-all font-mono text-[0.74rem]">
                      {workspaceLabel(document.metadata)}
                    </dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">File type</dt>
                    <dd className="detail-value">
                      {document.file_type}
                      {document.extension ? ` (${document.extension})` : ""}
                    </dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Size</dt>
                    <dd className="detail-value">{formatBytes(document.size_bytes)}</dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Pages</dt>
                    <dd className="detail-value">
                      {typeof document.page_count === "number" ? document.page_count : "—"}
                    </dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Sheets</dt>
                    <dd className="detail-value">
                      {document.sheet_names.length > 0 ? document.sheet_names.join(", ") : "—"}
                    </dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Uploaded</dt>
                    <dd className="detail-value">{formatDateTime(document.upload_time)}</dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Updated</dt>
                    <dd className="detail-value">{formatDateTime(document.updated_at)}</dd>
                  </div>
                  <div className="detail-row">
                    <dt className="detail-key">Content hash</dt>
                    <dd className="detail-value break-all font-mono text-[0.74rem]">
                      {document.content_hash}
                    </dd>
                  </div>
                </dl>

                <p className="context-panel__label mt-4">Metadata</p>
                <pre className="metadata-pre">{JSON.stringify(document.metadata, null, 2)}</pre>
              </div>

              <div className="dialog-foot">
                <Dialog.Close asChild>
                  <button type="button" className="btn btn--ghost">
                    Close
                  </button>
                </Dialog.Close>
                <button
                  type="button"
                  className="btn btn--secondary"
                  onClick={() => onReindex(document)}
                  disabled={reindexing}
                >
                  {reindexing ? (
                    <LoaderCircle className="size-4 spinner" aria-hidden="true" />
                  ) : (
                    <RotateCw className="size-4" aria-hidden="true" />
                  )}
                  {reindexing ? "Reindexing…" : "Reindex document"}
                </button>
              </div>
            </>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
