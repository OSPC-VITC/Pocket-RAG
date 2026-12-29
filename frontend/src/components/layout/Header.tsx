import {
  Boxes,
  History,
  Menu,
  MessageSquare,
  Settings2,
  FileText,
  SquarePen,
} from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { backendStatusCopy } from "@/lib/health"
import { ROUTES, type WorkspaceRoute } from "@/lib/router"
import { cn } from "@/lib/utils"

interface TabDefinition {
  route: WorkspaceRoute
  label: string
  href: string
  icon: typeof MessageSquare
}

const TABS: TabDefinition[] = [
  { route: "chat", label: "Chat", href: ROUTES.chat, icon: MessageSquare },
  { route: "knowledge", label: "Documents", href: ROUTES.knowledge, icon: FileText },
  { route: "architecture", label: "Architecture", href: ROUTES.architecture, icon: Boxes },
  { route: "settings", label: "Settings", href: ROUTES.settings, icon: Settings2 },
]

export interface HeaderProps {
  route: WorkspaceRoute
  onOpenSidebar: () => void
  onOpenHistory: () => void
  onNewChat: () => void
}

/** Thin translucent top navigation shared by every workspace screen. */
export function Header({ route, onOpenSidebar, onOpenHistory, onNewChat }: HeaderProps) {
  const { documents } = useDocuments()
  const { health, config, refreshHealth } = useBackend()
  const status = backendStatusCopy(health, config)
  const documentCount = documents.length

  return (
    <header className="top-nav">
      <div className="top-nav__inner">
        <div className="top-nav__left">
          <button
            type="button"
            className="icon-btn top-nav__menu"
            onClick={onOpenSidebar}
            aria-label="Open documents sidebar"
            title="Open documents sidebar"
          >
            <Menu className="size-5" aria-hidden="true" />
          </button>
          <a
            href={ROUTES.landing}
            className="top-brand"
            aria-label="Pocket-RAG home"
          >
            <span className="top-brand__name">
              Pocket-RAG
              <span className="top-brand__accent" aria-hidden="true">
                *
              </span>
            </span>
            <span className="top-brand__sub">Document RAG workspace</span>
          </a>
        </div>

        <nav className="top-tabs" aria-label="Workspace">
          {TABS.map((tab) => {
            const active = route === tab.route
            const Icon = tab.icon
            return (
              <a
                key={tab.route}
                href={tab.href}
                className={cn("top-tab", active && "top-tab--active")}
                aria-current={active ? "page" : undefined}
              >
                <Icon className="top-tab__icon" aria-hidden="true" />
                <span>{tab.label}</span>
                {tab.route === "knowledge" ? (
                  <span
                    className="nav-tab__count"
                    aria-label={`${documentCount} document${documentCount === 1 ? "" : "s"} in this workspace`}
                  >
                    {documentCount}
                  </span>
                ) : null}
              </a>
            )
          })}
        </nav>

        <div className="top-nav__right">
          <button
            type="button"
            className={`status-pill status-pill--${health.state}`}
            onClick={() => void refreshHealth()}
            title={`${status.label} — ${status.detail}. Click to refresh.`}
            aria-label={`Backend status: ${status.label}. ${status.detail}. Refresh.`}
          >
            <span className={`status-dot status-dot--${health.state}`} aria-hidden="true" />
            <span className="status-pill__label">{status.label}</span>
          </button>
          <span className="top-nav__divider" aria-hidden="true" />
          <button
            type="button"
            className="top-icon-btn"
            onClick={onOpenHistory}
            aria-label="Conversation history"
            title="Conversation history"
          >
            <History className="size-[1.05rem]" aria-hidden="true" />
          </button>
          <button
            type="button"
            className="top-icon-btn"
            onClick={onNewChat}
            aria-label="New conversation"
            title="New conversation"
          >
            <SquarePen className="size-[1.05rem]" aria-hidden="true" />
          </button>
        </div>
      </div>
    </header>
  )
}
