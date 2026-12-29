import { Dialog } from "radix-ui"
import { useCallback, useEffect, useState } from "react"

import { ArchitecturePage } from "@/pages/ArchitecturePage"
import { ChatPage } from "@/pages/ChatPage"
import { KnowledgePage } from "@/pages/KnowledgePage"
import { SettingsPage } from "@/pages/SettingsPage"
import { ConversationHistoryPanel } from "@/components/layout/ConversationHistoryPanel"
import { Header } from "@/components/layout/Header"
import { Sidebar } from "@/components/layout/Sidebar"
import { LandingBackdrop } from "@/components/ui/landing-backdrop"
import { useSessions } from "@/context/session-context"
import { useMediaQuery } from "@/hooks/useMediaQuery"
import { loadUiPreferences, saveUiPreferences, type UiPreferences } from "@/lib/prefs"
import { ROUTES, ROUTE_TITLES, navigateTo, type WorkspaceRoute } from "@/lib/router"

export interface AppLayoutProps {
  route: WorkspaceRoute
}

/**
 * Workspace shell floating over the shared landing backdrop: thin top nav,
 * translucent document sidebar (drawer on mobile), glass routed page and a
 * right-hand conversation history drawer.
 */
export function AppLayout({ route }: AppLayoutProps) {
  const { createNewSession } = useSessions()
  const [prefs, setPrefs] = useState<UiPreferences>(() => loadUiPreferences())
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const isInlineSidebar = useMediaQuery("(min-width: 768px)")

  useEffect(() => {
    saveUiPreferences(prefs)
  }, [prefs])

  useEffect(() => {
    if (isInlineSidebar) setSidebarDrawerOpen(false)
  }, [isInlineSidebar])

  useEffect(() => {
    document.title = ROUTE_TITLES[route]
  }, [route])

  const toggleSidebar = useCallback(() => {
    setPrefs((prev) => ({ ...prev, sidebarCollapsed: !prev.sidebarCollapsed }))
  }, [])

  const handleNewChat = useCallback(() => {
    createNewSession()
    navigateTo(ROUTES.chat)
    setHistoryOpen(false)
    setSidebarDrawerOpen(false)
  }, [createNewSession])

  const focusMain = () => {
    document.getElementById("main-content")?.focus()
  }

  const collapsed = isInlineSidebar && prefs.sidebarCollapsed

  return (
    <div className="app">
      <button type="button" className="skip-link" onClick={focusMain}>
        Skip to content
      </button>

      <div className="app-backdrop" aria-hidden="true">
        <LandingBackdrop />
      </div>

      <Header
        route={route}
        onOpenSidebar={() => setSidebarDrawerOpen(true)}
        onOpenHistory={() => setHistoryOpen(true)}
        onNewChat={handleNewChat}
      />

      <div className="app-shell">
        <div
          className={`app-body${collapsed ? " app-body--sidebar-collapsed" : ""}`}
        >
          {isInlineSidebar ? (
            <Sidebar
              collapsed={collapsed}
              onToggleCollapsed={toggleSidebar}
            />
          ) : null}

          <main id="main-content" className="app-main" tabIndex={-1}>
            {route === "chat" ? <ChatPage /> : null}
            {route === "knowledge" ? <KnowledgePage /> : null}
            {route === "architecture" ? <ArchitecturePage /> : null}
            {route === "settings" ? <SettingsPage /> : null}
          </main>
        </div>
      </div>

      {/* Mobile document sidebar drawer */}
      <Dialog.Root open={!isInlineSidebar && sidebarDrawerOpen} onOpenChange={setSidebarDrawerOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay" />
          <Dialog.Content
            className="drawer-content drawer-content--left drawer-content--glass"
            aria-describedby={undefined}
          >
            <Dialog.Title className="sr-only">Documents</Dialog.Title>
            <Sidebar
              mobile
              onClose={() => setSidebarDrawerOpen(false)}
              onNavigate={() => setSidebarDrawerOpen(false)}
            />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Conversation history drawer */}
      <Dialog.Root open={historyOpen} onOpenChange={setHistoryOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay" />
          <Dialog.Content
            className="drawer-content drawer-content--right drawer-content--glass"
            aria-describedby={undefined}
          >
            <Dialog.Title className="sr-only">Conversation history</Dialog.Title>
            <ConversationHistoryPanel onClose={() => setHistoryOpen(false)} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  )
}
