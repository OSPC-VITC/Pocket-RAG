import type { ChatRequest, ChatResult } from "@/types/chat"
import { apiFetch, ENDPOINTS } from "./client"

/**
 * POST /api/v1/chat. The backend is stateless: no conversation history is sent
 * or accepted. Workspace isolation is enforced with a metadata filter on the
 * workspace_id that is written to every uploaded chunk of a session.
 */
export const chatApi = {
  chat(request: ChatRequest, options: { signal?: AbortSignal } = {}): Promise<ChatResult> {
    return apiFetch<ChatResult>(ENDPOINTS.chat, {
      method: "POST",
      body: request,
      signal: options.signal,
      timeoutMs: 120_000,
    })
  },
}
