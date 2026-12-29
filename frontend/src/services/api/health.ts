import type { BackendHealth, ReadinessResponse } from "@/types/document"
import { apiFetchRaw, ENDPOINTS, toApiError } from "./client"

function isReadinessResponse(value: unknown): value is ReadinessResponse {
  if (!value || typeof value !== "object") return false
  const record = value as Record<string, unknown>
  return (
    (record.status === "ready" || record.status === "not_ready") &&
    typeof record.service === "string" &&
    typeof record.checks === "object" &&
    record.checks !== null
  )
}

export const healthApi = {
  async getHealth(): Promise<BackendHealth> {
    try {
      const raw = await apiFetchRaw(ENDPOINTS.readiness)
      let parsed: unknown
      try {
        parsed = JSON.parse(raw.text)
      } catch {
        parsed = undefined
      }
      if (isReadinessResponse(parsed)) {
        const state: BackendHealth["state"] =
          parsed.status === "ready" ? (parsed.degraded ? "degraded" : "ready") : "not_ready"
        return {
          state,
          readiness: parsed,
          checkedAt: Date.now(),
          message: parsed.status === "ready" ? undefined : "The backend reported an unavailable dependency.",
        }
      }
      return {
        state: "not_ready",
        readiness: null,
        checkedAt: Date.now(),
        message: `Unexpected readiness response (HTTP ${raw.status}).`,
      }
    } catch (error) {
      const apiError = toApiError(error)
      return {
        state: "offline",
        readiness: null,
        checkedAt: Date.now(),
        message: apiError.message,
      }
    }
  },
}
