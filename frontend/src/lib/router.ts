import { useEffect, useState } from "react"

export type AppRoute = "landing" | "chat" | "knowledge"

export const ROUTES = {
  landing: "/",
  chat: "#/app",
  knowledge: "#/app/knowledge",
} as const

export function parseRoute(hash: string): AppRoute {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "") || "/"
  if (path === "/app/knowledge" || path === "/app/memory") return "knowledge"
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
