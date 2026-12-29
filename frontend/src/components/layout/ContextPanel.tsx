import { FileText, PanelRightClose, RefreshCw, ShieldCheck } from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { useSessions } from "@/context/session-context"
import { formatDate, shortId } from "@/lib/format"
import { ROUTES } from "@/lib/router"
import { cn } from "@/lib/utils"

export interface ContextPanelProps {
  variant: "inline" | "drawer"
  onClose: () => void
}

/** Right-hand context panel: what this conversation is scoped to. */
export function ContextPanel({ variant, onClose }: ContextPanelProps) {
  const { activeSession } = useSessions()
  const { documents, loading, loaded, error, refreshDocuments } = useDocuments()
  const { health } = useBackend()

  const indexed = documents.filter((doc) => doc.status.toLowerCase() === "indexed").length
  const messageCount = activeSession.messages.length
  const preview = documents.slice(0, 6)

  return (
    <aside
      id="context-panel"
      className={cn("context-panel", variant === "drawer" && "context-panel--drawer", variant === "inline" && "context-panel--inline")}
      aria-label="Conversation context"
    >
      <div className="context-panel__head">
        <h2 className="context-panel__title">
          <span className="context-panel__eyebrow">This conversation</span>
          Context
        </h2>
        <button
          type="button"
          className="icon-btn icon-btn--sm"
          onClick={onClose}
          aria-label="Close context panel"
          title="Close context panel"
        >
          <PanelRightClose className="size-4" aria-hidden="true" />
        </button>
      </div>

      <div className="context-panel__section">
        <p className="context-panel__label">Active session</p>
        <div className="context-panel__session">
          <p className="context-panel__session-title">{activeSession.title}</p>
          <p className="context-panel__session-meta">
            Started {formatDate(activeSession.createdAt)} · ID {shortId(activeSession.id, 10)}
          </p>
        </div>
      </div>

      <div className="context-stat-grid">
        <div className="context-stat">
          <p className="context-stat__value">{documents.length}</p>
          <p className="context-stat__label">Documents here</p>
        </div>
        <div className="context-stat">
          <p className="context-stat__value">{messageCount}</p>
          <p className="context-stat__label">Messages</p>
        </div>
        <div className="context-stat">
          <p className="context-stat__value">{indexed}</p>
          <p className="context-stat__label">Indexed &amp; ready</p>
        </div>
        <div className="context-stat">
          <p className="context-stat__value">
            {health.state === "offline" ? "—" : health.state === "checking" ? "…" : "Live"}
          </p>
          <p className="context-stat__label">Backend link</p>
        </div>
      </div>

      <div className="context-panel__section">
        <div className="flex items-center justify-between gap-2">
          <p className="context-panel__label">Workspace documents</p>
          <button
            type="button"
            className="icon-btn icon-btn--sm"
            onClick={() => void refreshDocuments()}
            disabled={loading}
            aria-label="Refresh workspace documents"
            title="Refresh workspace documents"
          >
            <RefreshCw
              className={cn("size-3.5", loading && "spinner")}
              aria-hidden="true"
            />
          </button>
        </div>

        {(!loaded && !error) || (loading && documents.length === 0) ? (
          <div className="flex flex-col gap-2" role="status" aria-live="polite">
            <span className="sr-only">Loading documents…</span>
            {[0, 1, 2].map((row) => (
              <div key={row} className="skeleton h-12 w-full" aria-hidden="true" />
            ))}
          </div>
        ) : error && documents.length === 0 ? (
          <div className="banner banner--error" role="alert">
            <span className="banner__body">
              <span className="banner__title">Could not load documents</span>
              <span className="mt-0.5 block">{error}</span>
            </span>
          </div>
        ) : documents.length === 0 ? (
          <p className="side-empty px-0.5">
            No documents in this workspace yet. Upload files to ground answers in this conversation.
          </p>
        ) : (
          <div className="context-doc-list">
            {preview.map((doc) => (
              <div key={doc.document_id} className="context-doc">
                <FileText className="context-doc__icon size-3.5" aria-hidden="true" />
                <div className="context-doc__body">
                  <p className="context-doc__name" title={doc.filename}>
                    {doc.filename}
                  </p>
                  <p className="context-doc__meta">
                    {doc.status} · {doc.chunk_count} chunk{doc.chunk_count === 1 ? "" : "s"}
                  </p>
                </div>
              </div>
            ))}
            {documents.length > preview.length ? (
              <p className="side-empty px-0.5">
                +{documents.length - preview.length} more in the knowledge base
              </p>
            ) : null}
          </div>
        )}

        <a
          href={ROUTES.knowledge}
          className="btn btn--secondary btn--sm btn--block"
          onClick={onClose}
        >
          {documents.length === 0 ? "Add documents" : "Manage documents"}
        </a>
      </div>

      <div className="context-note">
        <ShieldCheck className="size-3.5" aria-hidden="true" />
        <span>
          Answers are searched only across documents uploaded to this conversation. Other
          conversations never share files or history.
        </span>
      </div>
    </aside>
  )
}
