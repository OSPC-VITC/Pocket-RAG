import { DropdownMenu } from "radix-ui"
import {
  Eye,
  FileSpreadsheet,
  FileText,
  LoaderCircle,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  RotateCw,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react"
import { useRef, useState, type ChangeEvent, type DragEvent } from "react"

import { DocumentDetailsDialog } from "@/components/knowledge/DocumentDetailsDialog"
import { UploadQueue } from "@/components/knowledge/UploadQueue"
import { ConfirmDialog } from "@/components/ui/ConfirmDialog"
import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { useSessions } from "@/context/session-context"
import { formatBytes, shortId } from "@/lib/format"
import { backendStatusCopy, isIndexedStatus } from "@/lib/health"
import { ROUTES } from "@/lib/router"
import { cn } from "@/lib/utils"
import type { DocumentRecord } from "@/types/document"

function DocumentIcon({ document }: { document: DocumentRecord }) {
  const extension = (document.extension || document.file_type).toLowerCase()
  if (extension.includes("xls") || extension.includes("csv") || extension.includes("sheet")) {
    return <FileSpreadsheet className="size-4" aria-hidden="true" />
  }
  return <FileText className="size-4" aria-hidden="true" />
}

export interface SidebarProps {
  collapsed?: boolean
  mobile?: boolean
  onToggleCollapsed?: () => void
  onClose?: () => void
  onNavigate?: () => void
}

/**
 * Translucent document sidebar: uploads, active sources for the active
 * session's workspace, per-document actions and real workspace statistics.
 */
export function Sidebar({
  collapsed = false,
  mobile = false,
  onToggleCollapsed,
  onClose,
  onNavigate,
}: SidebarProps) {
  const { activeSessionId } = useSessions()
  const { config, health } = useBackend()
  const {
    documents,
    tasks,
    loaded,
    loading,
    error,
    refreshDocuments,
    uploadFiles,
    removeDocument,
    reindexDocument,
    isReindexing,
  } = useDocuments()

  const inputRef = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)
  const [dragging, setDragging] = useState(false)
  const [detailDocId, setDetailDocId] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<DocumentRecord | null>(null)
  const [deleting, setDeleting] = useState(false)

  const accept = config.allowed_extensions.join(",")
  const status = backendStatusCopy(health, config)
  const indexedDocs = documents.filter((doc) => isIndexedStatus(doc.status))
  const indexedBytes = indexedDocs.reduce((total, doc) => total + Math.max(0, doc.size_bytes), 0)
  const activeUploads = tasks.filter(
    (task) => task.status === "uploading" || task.status === "processing",
  ).length
  const detailDoc = detailDocId
    ? (documents.find((doc) => doc.document_id === detailDocId) ?? null)
    : null

  const detailDialog = (
    <DocumentDetailsDialog
      document={detailDoc}
      onOpenChange={(open) => {
        if (!open) setDetailDocId(null)
      }}
      onReindex={(document) => void reindexDocument(document.document_id)}
      reindexing={detailDoc ? isReindexing(detailDoc.document_id) : false}
    />
  )

  const deleteDialog = (
    <ConfirmDialog
      open={pendingDelete !== null}
      onOpenChange={(open) => {
        if (!open && !deleting) setPendingDelete(null)
      }}
      title="Delete this document?"
      description={
        pendingDelete
          ? `“${pendingDelete.filename}” will be permanently removed from this conversation's workspace. Its indexed chunks, keyword entries and stored file are deleted, and future answers will no longer cite it. This cannot be undone.`
          : undefined
      }
      confirmLabel="Delete document"
      busy={deleting}
      onConfirm={() => {
        if (!pendingDelete || deleting) return
        setDeleting(true)
        void removeDocument(pendingDelete.document_id).then((ok) => {
          setDeleting(false)
          if (ok) setPendingDelete(null)
        })
      }}
    />
  )

  const openPicker = () => inputRef.current?.click()

  const handleFiles = (files: File[]) => {
    if (files.length === 0) return
    void uploadFiles(files)
  }

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ""
    handleFiles(files)
  }

  const handleDragEnter = (event: DragEvent<HTMLElement>) => {
    event.preventDefault()
    dragDepth.current += 1
    setDragging(true)
  }

  const handleDragOver = (event: DragEvent<HTMLElement>) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = "copy"
  }

  const handleDragLeave = (event: DragEvent<HTMLElement>) => {
    event.preventDefault()
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setDragging(false)
  }

  const handleDrop = (event: DragEvent<HTMLElement>) => {
    event.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    handleFiles(Array.from(event.dataTransfer.files))
  }

  const fileInput = (
    <input
      ref={inputRef}
      id="sidebar-file-input"
      type="file"
      multiple
      accept={accept}
      className="sr-only"
      tabIndex={-1}
      onChange={handleInputChange}
      data-testid="sidebar-file-input"
    />
  )

  if (collapsed && !mobile) {
    return (
      <aside
        className="doc-sidebar doc-sidebar--rail"
        aria-label="Document sidebar"
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {fileInput}
        <button
          type="button"
          className="icon-btn doc-rail__btn"
          onClick={onToggleCollapsed}
          aria-label="Expand documents sidebar"
          title="Expand documents sidebar"
        >
          <PanelLeftOpen className="size-4" aria-hidden="true" />
        </button>
        <button
          type="button"
          className="doc-rail__upload"
          onClick={openPicker}
          aria-label="Add documents"
          title="Add documents"
        >
          {activeUploads > 0 ? (
            <LoaderCircle className="size-4 spinner" aria-hidden="true" />
          ) : (
            <Plus className="size-4" aria-hidden="true" />
          )}
        </button>
        <ul className="doc-rail__list" aria-label="Active sources">
          {documents.slice(0, 6).map((doc) => (
            <li key={doc.document_id}>
              <button
                type="button"
                className="doc-rail__doc"
                onClick={() => setDetailDocId(doc.document_id)}
                aria-label={`View details for ${doc.filename}`}
                title={doc.filename}
              >
                <DocumentIcon document={doc} />
              </button>
            </li>
          ))}
        </ul>
        <div
          className="doc-rail__foot"
          title={`${indexedDocs.length} document${indexedDocs.length === 1 ? "" : "s"} indexed · ${formatBytes(indexedBytes)}`}
        >
          <span>{indexedDocs.length}</span>
        </div>
        {detailDialog}
        {deleteDialog}
      </aside>
    )
  }

  return (
    <aside
      className={cn("doc-sidebar", mobile && "doc-sidebar--drawer", dragging && "doc-sidebar--dragging")}
      aria-label="Document sidebar"
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {fileInput}

      {mobile ? (
        <div className="doc-sidebar__mobile-head">
          <span className="doc-sidebar__mobile-title">Documents</span>
          {onClose ? (
            <button
              type="button"
              className="icon-btn icon-btn--sm"
              onClick={onClose}
              aria-label="Close documents sidebar"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="doc-sidebar__top">
        <button
          type="button"
          className="doc-upload-btn"
          onClick={openPicker}
          aria-label="Add Documents"
          title={`Add documents (${config.allowed_extensions.join(", ")})`}
        >
          {activeUploads > 0 ? (
            <LoaderCircle className="size-4 spinner" aria-hidden="true" />
          ) : (
            <Plus className="size-4" aria-hidden="true" />
          )}
          <span>Add Documents</span>
        </button>
      </div>

      <div className="doc-sidebar__scroll">
        <UploadQueue />

        <div className="doc-sources__head">
          <span className="doc-sources__label">Active Sources</span>
          {loaded ? <span className="doc-sources__count">{documents.length}</span> : null}
        </div>

        {loading && !loaded ? (
          <div className="doc-source-skeletons" role="status" aria-live="polite">
            <span className="sr-only">Loading documents…</span>
            {[0, 1, 2].map((row) => (
              <div key={row} className="doc-source-skeleton" aria-hidden="true">
                <span className="skeleton size-4 rounded" />
                <span className="skeleton h-3 w-3/4 rounded" />
              </div>
            ))}
          </div>
        ) : error && documents.length === 0 && !loaded ? (
          <div className="doc-sources__empty" role="alert">
            <p>Could not load documents.</p>
            <p className="doc-sources__empty-detail">{error}</p>
            <button
              type="button"
              className="doc-sources__retry"
              onClick={() => void refreshDocuments()}
            >
              <RefreshCw className="size-3" aria-hidden="true" />
              Retry
            </button>
          </div>
        ) : loaded && documents.length === 0 ? (
          <div className="doc-sources__empty">
            <p>No documents yet.</p>
            <p className="doc-sources__empty-detail">
              Add a PDF, DOCX, TXT, MD, CSV, XLSX or XLS file to this workspace.
            </p>
            <a href={ROUTES.knowledge} className="doc-sources__retry" onClick={onNavigate}>
              Open Documents
            </a>
          </div>
        ) : (
          <ul className="doc-source-list" aria-label="Active sources">
            {documents.map((document) => {
              const reindexing = isReindexing(document.document_id)
              return (
                <li key={document.document_id} className="doc-source-row">
                  <button
                    type="button"
                    className="doc-source-row__main"
                    onClick={() => setDetailDocId(document.document_id)}
                    title={document.filename}
                  >
                    <span className="doc-source-row__icon">
                      <DocumentIcon document={document} />
                    </span>
                    <span className="doc-source-row__name">{document.filename}</span>
                    {reindexing ? (
                      <LoaderCircle
                        className="doc-source-row__spinner size-3.5 spinner"
                        aria-label="Reindexing"
                      />
                    ) : null}
                  </button>

                  <DropdownMenu.Root>
                    <DropdownMenu.Trigger asChild>
                      <button
                        type="button"
                        className="doc-source-row__menu"
                        aria-label={`Actions for ${document.filename}`}
                        title="Document actions"
                      >
                        <MoreHorizontal className="size-4" aria-hidden="true" />
                      </button>
                    </DropdownMenu.Trigger>
                    <DropdownMenu.Portal>
                      <DropdownMenu.Content
                        className="menu-content"
                        align="end"
                        sideOffset={6}
                      >
                        <DropdownMenu.Item
                          className="menu-item"
                          onSelect={() => setDetailDocId(document.document_id)}
                        >
                          <Eye className="size-3.5" aria-hidden="true" />
                          View details
                        </DropdownMenu.Item>
                        <DropdownMenu.Item
                          className="menu-item"
                          disabled={reindexing}
                          onSelect={() => void reindexDocument(document.document_id)}
                        >
                          <RotateCw
                            className={cn("size-3.5", reindexing && "spinner")}
                            aria-hidden="true"
                          />
                          {reindexing ? "Reindexing…" : "Reindex"}
                        </DropdownMenu.Item>
                        <DropdownMenu.Separator className="menu-separator" />
                        <DropdownMenu.Item
                          className="menu-item menu-item--danger"
                          onSelect={() => setPendingDelete(document)}
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                          Delete
                        </DropdownMenu.Item>
                      </DropdownMenu.Content>
                    </DropdownMenu.Portal>
                  </DropdownMenu.Root>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      <div className="doc-sidebar__footer">
        <div className="doc-sidebar__stats">
          <p className="doc-sidebar__stat-main">
            {loading && !loaded
              ? "Loading workspace…"
              : error && !loaded
                ? "Workspace unavailable"
                : `${indexedDocs.length} document${indexedDocs.length === 1 ? "" : "s"} indexed · ${formatBytes(indexedBytes)}`}
          </p>
          <p className="doc-sidebar__stat-sub">
            Workspace {shortId(activeSessionId, 8)} · {status.label}
          </p>
        </div>
        {onToggleCollapsed && !mobile ? (
          <button
            type="button"
            className="icon-btn icon-btn--sm doc-sidebar__collapse"
            onClick={onToggleCollapsed}
            aria-label="Collapse documents sidebar"
            title="Collapse documents sidebar"
          >
            <PanelLeftClose className="size-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {dragging ? (
        <div className="doc-sidebar__drop" aria-hidden="true">
          <UploadCloud className="size-5" aria-hidden="true" />
          <span>Drop files to add</span>
        </div>
      ) : null}

      {detailDialog}
      {deleteDialog}
    </aside>
  )
}
