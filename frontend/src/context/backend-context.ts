import { createContext, useContext } from "react"

import type { BackendHealth, PublicConfig } from "@/types/document"

export interface BackendContextValue {
  config: PublicConfig
  configSource: "backend" | "fallback"
  health: BackendHealth
  refreshHealth: () => Promise<void>
}

export const BackendContext = createContext<BackendContextValue | null>(null)

export function useBackend(): BackendContextValue {
  const context = useContext(BackendContext)
  if (!context) throw new Error("useBackend must be used inside BackendProvider")
  return context
}
