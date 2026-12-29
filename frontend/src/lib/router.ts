import { useEffect, useState } from "react"

export type AppRoute = "landing" | "chat" | "knowledge" | "architecture" | "settings"
export type WorkspaceRoute = Exclude<AppRoute, "landing">

export const ROUTES = {
  landing: "/",
  chat: "#/app",
  knowledge: "#/app/knowledge",
  architecture: "#/app/architecture",
  settings: "#/app/settings",
} as const

export const ROUTE_TITLES: Record<WorkspaceRoute, string> = {
  chat: "Chat · Pocket-RAG",
  knowledge: "Documents · Pocket-RAG",
  architecture: "Architecture · Pocket-RAG",
  settings: "Settings · Pocket-RAG",
}

export function parseRoute(hash: string): AppRoute {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "") || "/"
  if (path === "/app/architecture") return "architecture"
  if (path === "/app/settings") return "settings"
  if (path === "/app/knowledge" || path === "/app/documents" || path === "/app/memory") {
    return "knowledge"
  }
  if (path === "/app" || path.startsWith("/app/")) return "chat"
  return "landing"
}

export function navigateTo(hashPath: string): void {
  const target = hashPath.startsWith("#") ? hashPath : `#${hashPath}`
  if (window.location.hash === target) {
    window.dispatchEvent(new HashChangeEvent("hashchange"))
    return
  }
  window.location.hash = target
}

export function useHashRoute(): AppRoute {
  const [route, setRoute] = useState<AppRoute>(() => parseRoute(window.location.hash))

  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener("hashchange", onChange)
    return () => window.removeEventListener("hashchange", onChange)
  }, [])

  return route
}
