import { Menu, PanelRight } from "lucide-react"

import { useDocuments } from "@/hooks/useDocuments"
import { useSessions } from "@/context/session-context"
import { cn } from "@/lib/utils"

export interface HeaderProps {
  route: "chat" | "knowledge"
  contextOpen: boolean
  onOpenSidebar: () => void
  onToggleContext: () => void
}

export function Header({ route, contextOpen, onOpenSidebar, onToggleContext }: HeaderProps) {
  const { activeSession } = useSessions()
  const { documents } = useDocuments()

  const title = route === "knowledge" ? "Knowledge base" : activeSession.title
  const eyebrow = route === "knowledge" ? "Workspace" : "Conversation"

  return (
    <header className="app-header">
      <div className="header-left">
        <button
          type="button"
          className="icon-btn lg:hidden"
          onClick={onOpenSidebar}
          aria-label="Open navigation"
          title="Open navigation"
        >
          <Menu className="size-5" aria-hidden="true" />
        </button>
        <div className="header-titles">
          <span className="header-eyebrow">{eyebrow}</span>
          <span className="header-title" title={title}>
            {title}
          </span>
        </div>
      </div>

      <div className="header-actions">
        {route === "chat" ? (
          <button
            type="button"
            className={cn(
              "btn btn--secondary btn--sm header-context-btn",
              contextOpen && "border-amber/45",
            )}
            onClick={onToggleContext}
            aria-expanded={contextOpen}
            aria-controls="context-panel"
            aria-label={`Context panel, ${documents.length} document${documents.length === 1 ? "" : "s"} in this workspace`}
          >
            <PanelRight className="size-4" aria-hidden="true" />
            <span className="header-context-btn__label">Context</span>
            <span className="count-badge">{documents.length}</span>
          </button>
        ) : (
          <a href="#/app" className="btn btn--secondary btn--sm header-back">
            Back to chat
          </a>
        )}
      </div>
    </header>
  )
}
