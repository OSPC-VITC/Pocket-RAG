import type { BackendHealth, PublicConfig } from "@/types/document"

export interface BackendStatusCopy {
  /** Short label used in the top navigation status pill. */
  label: string
  /** Longer, accurate explanation for tooltips and settings. */
  detail: string
}

/** Map the backend readiness state to truthful, user-facing status copy. */
export function backendStatusCopy(health: BackendHealth, config: PublicConfig): BackendStatusCopy {
  switch (health.state) {
    case "ready":
      return {
        label: "Ready",
        detail: config.version ? `Backend v${config.version} · all readiness checks passed` : "All readiness checks passed",
      }
    case "degraded": {
      const llm = health.readiness?.checks.llm
      const llmConfigured = llm?.details.configured === false
      return {
        label: "Degraded",
        detail: llmConfigured ? "Backend reachable · LLM not configured" : "Backend reachable · running with warnings",
      }
    }
    case "not_ready":
      return { label: "Not ready", detail: "Backend reachable · a required dependency is unavailable" }
    case "offline":
      return { label: "Offline", detail: health.message ?? "Backend API cannot be reached" }
    default:
      return { label: "Checking", detail: "Contacting the health endpoint…" }
  }
}

const INDEXED_STATES = new Set(["indexed", "ready", "completed", "ingested"])

export function isIndexedStatus(status: string): boolean {
  return INDEXED_STATES.has(status.trim().toLowerCase())
}
