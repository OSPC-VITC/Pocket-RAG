import { createContext, useContext } from "react"

import type { ChatMessage } from "@/types/chat"
import type { ChatSession } from "@/types/session"

export interface SessionContextValue {
  /** Conversations ordered by most recent activity first. */
  sessions: ChatSession[]
  activeSessionId: string
  activeSession: ChatSession
  createNewSession: () => string
  selectSession: (sessionId: string) => void
  deleteSession: (sessionId: string) => void
  appendMessages: (sessionId: string, messages: ChatMessage[]) => void
  updateMessage: (
    sessionId: string,
    messageId: string,
    updater: (message: ChatMessage) => ChatMessage,
  ) => void
  getSession: (sessionId: string) => ChatSession | undefined
}

export const SessionContext = createContext<SessionContextValue | null>(null)

export function useSessions(): SessionContextValue {
  const context = useContext(SessionContext)
  if (!context) throw new Error("useSessions must be used inside SessionProvider")
  return context
}
