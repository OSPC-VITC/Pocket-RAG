import { createId } from "@/lib/id"
import type { ChatMessage } from "@/types/chat"
import type { ChatSession } from "@/types/session"

/**
 * Session + conversation persistence (browser-local, no user profiles).
 *
 * The current backend is stateless: it has no session, conversation-history or
 * per-user endpoints. Conversations are therefore stored in localStorage under
 * unique session ids and every chat request is sent independently with a
 * workspace_id filter for its own uploaded documents.
 *
 * Required backend additions for server-side persistence (not simulated here):
 *   POST   /api/v1/sessions                      -> { session_id, created_at }
 *   GET    /api/v1/sessions/{session_id}         -> session metadata + messages
 *   DELETE /api/v1/sessions/{session_id}         -> cascade messages + workspace docs
 *   GET    /api/v1/sessions/{session_id}/messages
 *   POST   /api/v1/chat  (extended)              -> accepts session_id and applies
 *                                                   history + workspace scope server-side
 */

export const SESSIONS_STORAGE_KEY = "pocket-rag:sessions:v1"
export const ACTIVE_SESSION_STORAGE_KEY = "pocket-rag:active-session:v1"
export const NEW_CHAT_TITLE = "New conversation"
const MAX_TITLE_LENGTH = 52

export function workspaceIdForSession(sessionId: string): string {
  return sessionId
}

export function createSession(now: Date = new Date()): ChatSession {
  const timestamp = now.toISOString()
  const id = createId("s")
  return {
    id,
    title: NEW_CHAT_TITLE,
    createdAt: timestamp,
    updatedAt: timestamp,
    messages: [],
  }
}

/** Build a short conversation title from the first meaningful user query. */
export function deriveSessionTitle(query: string): string {
  const cleaned = query
    .replace(/[#*_`>\-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
  if (!cleaned) return NEW_CHAT_TITLE
  if (cleaned.length <= MAX_TITLE_LENGTH) return cleaned
  const slice = cleaned.slice(0, MAX_TITLE_LENGTH - 1)
  const lastSpace = slice.lastIndexOf(" ")
  const trimmed = lastSpace > 24 ? slice.slice(0, lastSpace) : slice
  return `${trimmed.trimEnd()}…`
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function parseMessage(raw: unknown): ChatMessage | null {
  if (!isRecord(raw)) return null
  if (raw.role !== "user" && raw.role !== "assistant") return null
  if (typeof raw.id !== "string" || typeof raw.content !== "string") return null
  if (typeof raw.createdAt !== "string") return null
  const status =
    raw.status === "pending" || raw.status === "complete" || raw.status === "error"
      ? raw.status
      : "complete"
  const message: ChatMessage = {
    id: raw.id,
    role: raw.role,
    content: raw.content,
    createdAt: raw.createdAt,
    status,
  }
  if (typeof raw.query === "string") message.query = raw.query
  if (isRecord(raw.result)) message.result = raw.result as unknown as ChatMessage["result"]
  if (isRecord(raw.error) && typeof raw.error.message === "string") {
    message.error = {
      message: raw.error.message,
      code: typeof raw.error.code === "string" ? raw.error.code : undefined,
      status: typeof raw.error.status === "number" ? raw.error.status : undefined,
      requestId: typeof raw.error.requestId === "string" ? raw.error.requestId : undefined,
      retryable: raw.error.retryable !== false,
    }
  }
  // A request in flight when the page closed can never finish; make it retryable.
  if (status === "pending") {
    message.status = "error"
    message.error = {
      message: "The response was interrupted when the page reloaded. Regenerate to try again.",
      code: "interrupted",
      retryable: true,
    }
  }
  return message
}

export function sanitizeSession(raw: unknown): ChatSession | null {
  if (!isRecord(raw)) return null
  if (typeof raw.id !== "string" || !raw.id.trim()) return null
  const createdAt = typeof raw.createdAt === "string" ? raw.createdAt : new Date().toISOString()
  const updatedAt = typeof raw.updatedAt === "string" ? raw.updatedAt : createdAt
  const messages = Array.isArray(raw.messages)
    ? raw.messages.map(parseMessage).filter((message): message is ChatMessage => message !== null)
    : []
  return {
    id: raw.id,
    title: typeof raw.title === "string" && raw.title.trim() ? raw.title : NEW_CHAT_TITLE,
    createdAt,
    updatedAt,
    messages,
  }
}

export function loadSessions(): ChatSession[] {
  try {
    const raw = window.localStorage.getItem(SESSIONS_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    const seen = new Set<string>()
    const sessions: ChatSession[] = []
    for (const item of parsed) {
      const session = sanitizeSession(item)
      if (session && !seen.has(session.id)) {
        seen.add(session.id)
        sessions.push(session)
      }
    }
    return sessions
  } catch {
    return []
  }
}

export function saveSessions(sessions: ChatSession[]): void {
  try {
    window.localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify(sessions))
  } catch {
    // Storage can be unavailable (private browsing / quota); the live app still works.
  }
}

export function loadActiveSessionId(): string | null {
  try {
    return window.localStorage.getItem(ACTIVE_SESSION_STORAGE_KEY)
  } catch {
    return null
  }
}

export function saveActiveSessionId(sessionId: string): void {
  try {
    window.localStorage.setItem(ACTIVE_SESSION_STORAGE_KEY, sessionId)
  } catch {
    // Best effort only.
  }
}
