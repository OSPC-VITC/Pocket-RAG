import { FilePlus2, RefreshCw } from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { ROUTES } from "@/lib/router"

/** Centered first-run state for a conversation without messages. */
export function EmptyChatState() {
  const { documents, loaded, loading, error, refreshDocuments } = useDocuments()
  const { health } = useBackend()

  const offline = health.state === "offline" || health.state === "not_ready"
  const noDocuments = loaded && documents.length === 0 && !error

  return (
    <div className="chat-empty">
      <h1 className="chat-empty__title">Ask Pocket-RAG</h1>
      <p className="chat-empty__subtitle">Intelligent retrieval from your documents</p>

      <div className="chat-empty__status" aria-live="polite">
        {loading && !loaded ? (
          <p className="chat-empty__hint">Loading this workspace&apos;s documents…</p>
        ) : error && documents.length === 0 ? (
          <div className="empty-note empty-note--error" role="alert">
            <p className="empty-note__title">Could not load this workspace&apos;s documents</p>
            <p className="empty-note__detail">{error}</p>
            <button
              type="button"
              className="empty-note__action"
              onClick={() => void refreshDocuments()}
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Retry
            </button>
          </div>
        ) : noDocuments ? (
          <div className="empty-note">
            <FilePlus2 className="size-4" aria-hidden="true" />
            <p className="empty-note__detail">
              No documents in this workspace yet. Add PDF, DOCX, TXT, MD, CSV, XLSX or XLS files to
              start asking grounded questions.
            </p>
            <a href={ROUTES.knowledge} className="empty-note__action">
              Open Documents
            </a>
          </div>
        ) : offline ? (
          <p className="chat-empty__hint">
            Backend {health.state === "offline" ? "offline" : "not ready"} — answers are paused
            until it is reachable.
          </p>
        ) : null}
      </div>
    </div>
  )
}
