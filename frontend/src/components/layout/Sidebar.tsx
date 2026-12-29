import {
  Library,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Search,
  SquarePen,
  Trash2,
  X,
} from "lucide-react"
import { useMemo, useState } from "react"

import { ConfirmDialog } from "@/components/ui/ConfirmDialog"
import { useBackend } from "@/context/backend-context"
import { useDocumentsContext } from "@/context/documents-context"
import { useSessions } from "@/context/session-context"
import { useToast } from "@/context/toast-context"
import { formatRelativeTime, sessionGroup, type SessionGroupLabel } from "@/lib/format"
import { ROUTES, navigateTo, type AppRoute } from "@/lib/router"
import { cn } from "@/lib/utils"
import { useDebouncedValue } from "@/hooks/useDebouncedValue"
import type { BackendHealth, PublicConfig } from "@/types/document"
import type { ChatSession } from "@/types/session"

const GROUP_ORDER: SessionGroupLabel[] = ["Today", "Yesterday", "Previous"]

function healthCopy(health: BackendHealth, config: PublicConfig): { label: string; detail: string } {
  switch (health.state) {
    case "ready":
      return {
        label: "Backend ready",
        detail: config.version ? `v${config.version} · all checks passed` : "All checks passed",
      }
    case "degraded": {
      const llm = health.readiness?.checks.llm
      const llmConfigured = llm?.details.configured === false
      return {
        label: "Backend degraded",
        detail: llmConfigured ? "LLM not configured" : "Running with warnings",
      }
    }
    case "not_ready":
      return { label: "Backend not ready", detail: "A required dependency is down" }
    case "offline":
      return { label: "Backend offline", detail: "Start the API server" }
    default:
      return { label: "Checking backend", detail: "Contacting health endpoint…" }
  }
}

export interface SidebarProps {
  route: AppRoute
  collapsed?: boolean
  mobile?: boolean
  onToggleCollapsed?: () => void
  onClose?: () => void
  onNavigate?: () => void
}

export function Sidebar({
  route,
  collapsed = false,
  mobile = false,
  onToggleCollapsed,
  onClose,
  onNavigate,
}: SidebarProps) {
  const { sessions, activeSessionId, createNewSession, selectSession, deleteSession } = useSessions()
  const { purgeWorkspace } = useDocumentsContext()
  const { health, config, refreshHealth } = useBackend()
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

  const status = healthCopy(health, config)
  const homeHref = "#/"

  const handleNewChat = () => {
    createNewSession()
    navigateTo(ROUTES.chat)
    onNavigate?.()
  }

  const handleSelect = (sessionId: string) => {
    selectSession(sessionId)
    navigateTo(ROUTES.chat)
    onNavigate?.()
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
    onNavigate?.()
  }

  return (
    <div
      className={cn("app-sidebar", mobile && "app-sidebar--drawer")}
      data-collapsed={collapsed ? "true" : "false"}
    >
      <div className="app-sidebar__head">
        <a
          href={homeHref}
          className={cn("brand", collapsed && "brand--mark")}
          aria-label="Pocket-RAG home"
          onClick={onNavigate}
        >
          {collapsed ? (
            <>
              P<span className="brand__accent">*</span>
            </>
          ) : (
            <>
              Pocket-RAG<span className="brand__accent">*</span>
            </>
          )}
        </a>
        {mobile && onClose ? (
          <button
            type="button"
            className="icon-btn"
            aria-label="Close navigation"
            onClick={onClose}
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      <div className="app-sidebar__body">
        <button
          type="button"
          className="btn btn--primary side-new"
          onClick={handleNewChat}
          aria-label="New conversation"
          title="New conversation"
        >
          <SquarePen className="size-4" aria-hidden="true" />
          {collapsed ? null : <span>New conversation</span>}
        </button>

        <nav aria-label="Workspace" className="side-nav">
          <a
            href={ROUTES.chat}
            className={cn("side-nav__item", route === "chat" && "side-nav__item--active")}
            aria-current={route === "chat" ? "page" : undefined}
            aria-label="Chat"
            title="Chat"
            onClick={onNavigate}
          >
            <MessageSquare className="size-4" aria-hidden="true" />
            {collapsed ? null : <span>Chat</span>}
          </a>
          <a
            href={ROUTES.knowledge}
            className={cn("side-nav__item", route === "knowledge" && "side-nav__item--active")}
            aria-current={route === "knowledge" ? "page" : undefined}
            aria-label="Knowledge base"
            title="Knowledge base"
            onClick={onNavigate}
          >
            <Library className="size-4" aria-hidden="true" />
            {collapsed ? null : <span>Knowledge base</span>}
          </a>
        </nav>

        {collapsed ? null : (
          <div className="side-section side-section--history">
            <div className="side-section__head">
              <p className="side-section__title">Conversations</p>
            </div>

            <div className="side-search">
              <Search
                className="side-search__icon size-3.5"
                aria-hidden="true"
              />
              <input
                type="search"
                className="side-search__input"
                placeholder="Search conversations"
                aria-label="Search conversations"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>

            {groups.length === 0 ? (
              <p className="side-empty">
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
        )}
      </div>

      <div className="app-sidebar__footer">
        <button
          type="button"
          className="side-status"
          onClick={() => void refreshHealth()}
          title={`${status.label} — ${status.detail}. Click to refresh.`}
          aria-label={`${status.label}. ${status.detail}. Refresh backend status.`}
        >
          <span
            className={`status-dot status-dot--${health.state}`}
            aria-hidden="true"
          />
          {collapsed ? null : (
            <span className="side-status__text">
              <span className="side-status__label">{status.label}</span>
              <span className="side-status__detail">{status.detail}</span>
            </span>
          )}
          {collapsed ? null : (
            <RefreshCw
              className={cn(
                "ml-auto size-3.5 shrink-0 opacity-60",
                health.state === "checking" && "spinner",
              )}
              aria-hidden="true"
            />
          )}
        </button>

        {collapsed ? null : (
          <p className="px-2 text-[0.68rem] leading-relaxed text-paper-dim">
            Local sessions. No account or cloud sync.
          </p>
        )}

        {onToggleCollapsed ? (
          <button
            type="button"
            className="icon-btn icon-btn--sm self-start"
            onClick={onToggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <PanelLeftOpen className="size-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="size-4" aria-hidden="true" />
            )}
          </button>
        ) : null}
      </div>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null)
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
