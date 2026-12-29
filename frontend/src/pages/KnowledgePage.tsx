import {
  AlertTriangle,
  FileText,
  RefreshCw,
  ShieldCheck,
  WifiOff,
} from "lucide-react"
import { useState } from "react"

import { DocumentCard } from "@/components/knowledge/DocumentCard"
import { DocumentDetailsDialog } from "@/components/knowledge/DocumentDetailsDialog"
import { FileUploader } from "@/components/knowledge/FileUploader"
import { UploadQueue } from "@/components/knowledge/UploadQueue"
import { useBackend } from "@/context/backend-context"
import { useSessions } from "@/context/session-context"
import { useDocuments } from "@/hooks/useDocuments"
import { shortId } from "@/lib/format"
import type { DocumentRecord } from "@/types/document"

function LibrarySkeleton() {
  return (
    <div className="doc-list" role="status" aria-live="polite">
      <span className="sr-only">Loading documents…</span>
      {[0, 1, 2].map((row) => (
        <div key={row} className="doc-card" aria-hidden="true">
          <div className="skeleton h-10 w-10 rounded-xl" />
          <div className="doc-card__main flex flex-col gap-2">
            <div className="skeleton h-3.5 w-2/3" />
            <div className="skeleton h-3 w-1/2" />
            <div className="skeleton h-4 w-24" />
          </div>
        </div>
      ))}
    </div>
  )
}

/** Knowledge base for the active conversation's isolated workspace. */
export function KnowledgePage() {
  const { activeSession } = useSessions()
  const { config, health, refreshHealth } = useBackend()
  const docs = useDocuments()
  const {
    documents,
    loading,
    loaded,
    error,
    refreshDocuments,
    removeDocument,
    reindexDocument,
    isReindexing,
  } = docs

  const [detailDocId, setDetailDocId] = useState<string | null>(null)
  const detailDoc = detailDocId
    ? (documents.find((doc) => doc.document_id === detailDocId) ?? null)
    : null

  const llmCheck = health.readiness?.checks.llm
  const llmMissing = llmCheck?.details.configured === false
  const offline = health.state === "offline" || health.state === "not_ready"
  const initialLoading = (!loaded && !error) || (loading && documents.length === 0)

  const handleReindex = (document: DocumentRecord) => {
    void reindexDocument(document.document_id)
  }

  const libraryMeta = loading
    ? "Refreshing…"
    : `${documents.length} document${documents.length === 1 ? "" : "s"} in this workspace`

  return (
    <div className="glass-panel page-scroll">
      <div className="page-inner">
        <header className="page-head">
          <div className="min-w-0">
            <p className="page-eyebrow">Workspace</p>
            <h1 className="page-title">Documents</h1>
            <p className="page-subtitle">
              Files uploaded here belong to{" "}
              <strong className="font-medium text-paper">“{activeSession.title}”</strong> and only
              this conversation can search them. Open History in the top bar to switch
              conversations and manage another workspace.
            </p>
          </div>
          <span
            className="chip chip--neutral"
            title={`Workspace ID: ${activeSession.id}`}
          >
            <ShieldCheck className="size-3.5" aria-hidden="true" />
            Workspace {shortId(activeSession.id, 8)}
          </span>
        </header>

        {offline ? (
          <div className="banner banner--error mb-4" role="alert">
            <WifiOff className="banner__icon size-4" aria-hidden="true" />
            <div className="banner__body">
              <p className="banner__title">
                Backend {health.state === "offline" ? "offline" : "not ready"}
              </p>
              <p className="mt-0.5">
                {health.state === "offline"
                  ? "The Pocket-RAG API cannot be reached. Uploading, listing and deleting documents will fail until it is back."
                  : (health.message ?? "A required backend dependency is unavailable. Document actions may fail.")}
              </p>
              <button
                type="button"
                className="btn btn--secondary btn--sm mt-2.5"
                onClick={() => void refreshHealth()}
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                Retry connection
              </button>
            </div>
          </div>
        ) : null}

        {health.state === "degraded" ? (
          <div className="banner banner--warn mb-4" role="status">
            <AlertTriangle className="banner__icon size-4" aria-hidden="true" />
            <div className="banner__body">
              <p className="banner__title">
                {llmMissing ? "Chat generation is not configured" : "Backend running in degraded mode"}
              </p>
              <p className="mt-0.5">
                {llmMissing
                  ? "You can upload and index documents, but asking questions will fail until a generation model is configured on the backend."
                  : "Some capabilities may be unavailable. Document upload, indexing and deletion still work."}
              </p>
            </div>
          </div>
        ) : null}

        <section className="page-section" aria-labelledby="upload-heading">
          <div className="page-section__head">
            <div>
              <h2 id="upload-heading" className="page-section__title">
                Add documents
              </h2>
              <p className="page-section__meta">
                Files are indexed on the backend before they can be cited in answers.
              </p>
            </div>
          </div>
          <FileUploader />
          <UploadQueue />
        </section>

        <section className="page-section" aria-labelledby="library-heading">
          <div className="page-section__head">
            <div>
              <h2 id="library-heading" className="page-section__title">
                Library
              </h2>
              <p className="page-section__meta" role="status" aria-live="polite">
                {libraryMeta}
                {config.version ? ` · backend v${config.version}` : ""}
              </p>
            </div>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => void refreshDocuments()}
              disabled={loading}
            >
              <RefreshCw
                className={loading ? "size-3.5 spinner" : "size-3.5"}
                aria-hidden="true"
              />
              Refresh
            </button>
          </div>

          {error && documents.length > 0 ? (
            <div className="banner banner--error" role="alert">
              <AlertTriangle className="banner__icon size-4" aria-hidden="true" />
              <div className="banner__body">
                <p className="banner__title">Could not refresh documents</p>
                <p className="mt-0.5">{error}</p>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm mt-2.5"
                  onClick={() => void refreshDocuments()}
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  Try again
                </button>
              </div>
            </div>
          ) : null}

          {initialLoading ? (
            <LibrarySkeleton />
          ) : error && documents.length === 0 ? (
            <div className="state-panel" role="alert">
              <span className="state-panel__icon" aria-hidden="true">
                <WifiOff className="size-4" />
              </span>
              <p className="state-panel__title">Documents could not be loaded</p>
              <p className="state-panel__text">{error}</p>
              <div className="state-panel__actions">
                <button
                  type="button"
                  className="btn btn--secondary btn--sm"
                  onClick={() => void refreshDocuments()}
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  Try again
                </button>
              </div>
            </div>
          ) : documents.length === 0 ? (
            <div className="state-panel">
              <span className="state-panel__icon" aria-hidden="true">
                <FileText className="size-4" />
              </span>
              <p className="state-panel__title">No documents yet</p>
              <p className="state-panel__text">
                Use the uploader above to add PDF, Word, text, Markdown, CSV or Excel files. Each
                file appears here with its real backend status once indexing completes.
              </p>
              <div className="state-panel__actions">
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  onClick={() => {
                    const input = document.getElementById("document-file-input")
                    if (input instanceof HTMLInputElement) input.click()
                  }}
                >
                  Add your first document
                </button>
              </div>
            </div>
          ) : (
            <ul className="doc-list" aria-label="Workspace documents">
              {documents.map((document) => (
                <DocumentCard
                  key={document.document_id}
                  document={document}
                  reindexing={isReindexing(document.document_id)}
                  onView={(doc) => setDetailDocId(doc.document_id)}
                  onReindex={handleReindex}
                  onDelete={removeDocument}
                />
              ))}
            </ul>
          )}
        </section>
      </div>

      <DocumentDetailsDialog
        document={detailDoc}
        onOpenChange={(open) => {
          if (!open) setDetailDocId(null)
        }}
        onReindex={handleReindex}
        reindexing={detailDoc ? isReindexing(detailDoc.document_id) : false}
      />
    </div>
  )
}
