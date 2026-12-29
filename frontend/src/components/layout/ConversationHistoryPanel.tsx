import { Plus, Search, Trash2, X } from "lucide-react"
import { useMemo, useState } from "react"

import { ConfirmDialog } from "@/components/ui/ConfirmDialog"
import { useDocumentsContext } from "@/context/documents-context"
import { useSessions } from "@/context/session-context"
import { useToast } from "@/context/toast-context"
import { useDebouncedValue } from "@/hooks/useDebouncedValue"
import { formatRelativeTime, sessionGroup, type SessionGroupLabel } from "@/lib/format"
import { ROUTES, navigateTo } from "@/lib/router"
import { cn } from "@/lib/utils"
import type { ChatSession } from "@/types/session"

const GROUP_ORDER: SessionGroupLabel[] = ["Today", "Yesterday", "Previous"]

export interface ConversationHistoryPanelProps {
  onClose?: () => void
}

/**
 * Browser-local conversation history. Each session has its own workspace id;
 * deleting a conversation also removes the documents stored in its workspace.
 */
export function ConversationHistoryPanel({ onClose }: ConversationHistoryPanelProps) {
  const { sessions, activeSessionId, createNewSession, selectSession, deleteSession } = useSessions()
  const { purgeWorkspace } = useDocumentsContext()
  const { toast } = useToast()

  const [query, setQuery] = useState("")
  const debouncedQuery = useDebouncedValue(query, 120)
  const [pendingDelete, setPendingDelete] = useState<ChatSession | null>(null)
  const [deleting, setDeleting] = useState(false)

  const groups = useMemo(() => {
    const needle = debouncedQuery.trim().toLowerCase()
    const visible = needle
      ? sessions.filter((session) => session.title.toLowerCase().includes(needle))
      : sessions
    return GROUP_ORDER.map((label) => ({
      label,
      items: visible.filter((session) => sessionGroup(session.updatedAt) === label),
    })).filter((group) => group.items.length > 0)
  }, [sessions, debouncedQuery])

  const handleNewChat = () => {
    createNewSession()
    navigateTo(ROUTES.chat)
    onClose?.()
  }

  const handleSelect = (sessionId: string) => {
    selectSession(sessionId)
    navigateTo(ROUTES.chat)
    onClose?.()
  }

  const handleConfirmDelete = async () => {
    if (!pendingDelete || deleting) return
    const target = pendingDelete
    setDeleting(true)
    const purge = await purgeWorkspace(target.id)
    deleteSession(target.id)
    setDeleting(false)
    setPendingDelete(null)
    if (purge.failed > 0) {
      toast({
        tone: "error",
        title: "Conversation deleted, but some files may remain",
        description: `${purge.deleted} document${purge.deleted === 1 ? "" : "s"} removed, ${purge.failed} could not be deleted from the backend.`,
      })
    } else {
      toast({
        tone: "success",
        title: "Conversation deleted",
        description:
          purge.deleted > 0
            ? `${purge.deleted} workspace document${purge.deleted === 1 ? "" : "s"} removed.`
            : "No documents were stored in this workspace.",
      })
    }
  }

  return (
    <div className="history-panel">
      <div className="history-panel__head">
        <div>
          <p className="history-panel__eyebrow">Conversations</p>
          <h2 className="history-panel__title">History</h2>
        </div>
        {onClose ? (
          <button
            type="button"
            className="icon-btn icon-btn--sm"
            onClick={onClose}
            aria-label="Close conversation history"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      <button type="button" className="history-new" onClick={handleNewChat}>
        <Plus className="size-4" aria-hidden="true" />
        New conversation
      </button>

      <div className="history-search">
        <Search className="history-search__icon size-3.5" aria-hidden="true" />
        <input
          type="search"
          className="history-search__input"
          placeholder="Search conversations"
          aria-label="Search conversations"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>

      <div className="history-panel__scroll">
        {groups.length === 0 ? (
          <p className="history-empty">
            {query.trim()
              ? `No conversations match “${query.trim()}”.`
              : "No conversations yet. Start one above."}
          </p>
        ) : (
          <div className="history-groups">
            {groups.map((group) => (
              <div key={group.label} className="history-group">
                <p className="history-group__label">{group.label}</p>
                {group.items.map((session) => {
                  const active = session.id === activeSessionId
                  return (
                    <div
                      key={session.id}
                      className={cn("history-item", active && "history-item--active")}
                    >
                      <button
                        type="button"
                        className="history-item__main"
                        onClick={() => handleSelect(session.id)}
                        aria-current={active ? "page" : undefined}
                        title={session.title}
                      >
                        <span className="history-item__title">{session.title}</span>
                        <span className="history-item__meta">
                          {formatRelativeTime(session.updatedAt)}
                          {session.messages.length > 0
                            ? ` · ${session.messages.length} message${session.messages.length === 1 ? "" : "s"}`
                            : ""}
                        </span>
                      </button>
                      <button
                        type="button"
                        className="icon-btn icon-btn--sm icon-btn--danger history-item__delete"
                        aria-label={`Delete conversation: ${session.title}`}
                        title="Delete conversation"
                        onClick={() => setPendingDelete(session)}
                      >
                        <Trash2 className="size-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="history-panel__note">
        Conversations and their workspace documents live in this browser only. The backend is
        stateless and stores no chat history.
      </p>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open && !deleting) setPendingDelete(null)
        }}
        title="Delete this conversation?"
        description={
          pendingDelete
            ? `“${pendingDelete.title}” and its messages will be removed from this browser. Documents uploaded to this conversation are permanently deleted from its backend workspace too. This cannot be undone.`
            : undefined
        }
        confirmLabel="Delete conversation"
        busy={deleting}
        onConfirm={() => void handleConfirmDelete()}
      />
    </div>
  )
}
