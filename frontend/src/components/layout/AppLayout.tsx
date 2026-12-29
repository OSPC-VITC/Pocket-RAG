import { Dialog } from "radix-ui"
import { useCallback, useEffect, useState } from "react"

import { ChatPage } from "@/pages/ChatPage"
import { KnowledgePage } from "@/pages/KnowledgePage"
import { ContextPanel } from "@/components/layout/ContextPanel"
import { Header } from "@/components/layout/Header"
import { Sidebar } from "@/components/layout/Sidebar"
import { useMediaQuery } from "@/hooks/useMediaQuery"
import { loadUiPreferences, saveUiPreferences, type UiPreferences } from "@/lib/prefs"
import type { AppRoute } from "@/lib/router"

export interface AppLayoutProps {
  route: Exclude<AppRoute, "landing">
}

/** App shell: sidebar (or drawer), header, routed page and contextual panel. */
export function AppLayout({ route }: AppLayoutProps) {
  const [prefs, setPrefs] = useState<UiPreferences>(() => loadUiPreferences())
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false)
  const isDesktop = useMediaQuery("(min-width: 1024px)")
  const isWide = useMediaQuery("(min-width: 1280px)")
  const contextOpen = prefs.contextPanelOpen

  useEffect(() => {
    saveUiPreferences(prefs)
  }, [prefs])

  useEffect(() => {
    if (isDesktop) setSidebarDrawerOpen(false)
  }, [isDesktop])

  useEffect(() => {
    document.title =
      route === "knowledge" ? "Knowledge base · Pocket-RAG" : "Chat · Pocket-RAG"
  }, [route])

  const toggleSidebar = useCallback(() => {
    setPrefs((prev) => ({ ...prev, sidebarCollapsed: !prev.sidebarCollapsed }))
  }, [])

  const toggleContext = useCallback(() => {
    setPrefs((prev) => ({ ...prev, contextPanelOpen: !prev.contextPanelOpen }))
  }, [])

  const closeContext = useCallback(() => {
    setPrefs((prev) => ({ ...prev, contextPanelOpen: false }))
  }, [])

  const focusMain = () => {
    const main = document.getElementById("main-content")
    main?.focus()
  }

  const contextAsDrawer = route === "chat" && contextOpen && !isWide
  const contextInline = route === "chat" && contextOpen && isWide

  return (
    <>
      <button type="button" className="skip-link" onClick={focusMain}>
        Skip to content
      </button>

      <div className="app-shell">
        {isDesktop ? (
          <Sidebar route={route} collapsed={prefs.sidebarCollapsed} onToggleCollapsed={toggleSidebar} />
        ) : null}

        <div className="app-main">
          <Header
            route={route}
            contextOpen={contextOpen}
            onOpenSidebar={() => setSidebarDrawerOpen(true)}
            onToggleContext={toggleContext}
          />

          <main id="main-content" className="app-content" tabIndex={-1}>
            {route === "chat" ? <ChatPage /> : <KnowledgePage />}
            {contextInline ? <ContextPanel variant="inline" onClose={closeContext} /> : null}
          </main>
        </div>
      </div>

      {/* Mobile / tablet navigation drawer */}
      <Dialog.Root open={!isDesktop && sidebarDrawerOpen} onOpenChange={setSidebarDrawerOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay" />
          <Dialog.Content
            className="drawer-content drawer-content--left"
            aria-describedby={undefined}
            aria-label="Navigation and conversation history"
          >
            <Dialog.Title className="sr-only">Navigation and conversation history</Dialog.Title>
            <Sidebar
              route={route}
              mobile
              onClose={() => setSidebarDrawerOpen(false)}
              onNavigate={() => setSidebarDrawerOpen(false)}
            />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Context drawer below 1280px */}
      <Dialog.Root open={contextAsDrawer} onOpenChange={(open) => (open ? undefined : closeContext())}>
        <Dialog.Portal>
          <Dialog.Overlay className="dialog-overlay" />
          <Dialog.Content
            className="drawer-content drawer-content--right"
            aria-describedby={undefined}
            aria-label="Conversation context"
          >
            <Dialog.Title className="sr-only">Conversation context</Dialog.Title>
            <ContextPanel variant="drawer" onClose={closeContext} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  )
}
