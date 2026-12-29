import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react"

import { SessionContext, type SessionContextValue } from "@/context/session-context"
import {
  createSession,
  deriveSessionTitle,
  loadActiveSessionId,
  loadSessions,
  NEW_CHAT_TITLE,
  saveActiveSessionId,
  saveSessions,
} from "@/services/api/sessions"
import type { ChatMessage } from "@/types/chat"
import type { ChatSession } from "@/types/session"

interface SessionState {
  sessions: ChatSession[]
  activeSessionId: string
}

function sortByActivity(sessions: ChatSession[]): ChatSession[] {
  return [...sessions].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
}

function createInitialState(): SessionState {
  const loaded = loadSessions()
  const sessions = loaded.length > 0 ? loaded : [createSession()]
  const storedActive = loadActiveSessionId()
  const ordered = sortByActivity(sessions)
  const active =
    (storedActive && sessions.find((session) => session.id === storedActive)?.id) ||
    ordered[0]?.id ||
    sessions[0]!.id
  return { sessions, activeSessionId: active }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>(createInitialState)
  const stateRef = useRef(state)
  stateRef.current = state

  useEffect(() => {
    saveSessions(state.sessions)
    saveActiveSessionId(state.activeSessionId)
  }, [state])

  const createNewSession = useCallback((): string => {
    const current = stateRef.current
    const empty = current.sessions.find((session) => session.messages.length === 0)
    if (empty) {
      setState((prev) => ({ ...prev, activeSessionId: empty.id }))
      return empty.id
    }
    const session = createSession()
    setState((prev) => ({
      sessions: [...prev.sessions, session],
      activeSessionId: session.id,
    }))
    return session.id
  }, [])

  const selectSession = useCallback((sessionId: string) => {
    setState((prev) =>
      prev.sessions.some((session) => session.id === sessionId)
        ? { ...prev, activeSessionId: sessionId }
        : prev,
    )
  }, [])

  const deleteSession = useCallback((sessionId: string) => {
    setState((prev) => {
      if (!prev.sessions.some((session) => session.id === sessionId)) return prev
      const remaining = prev.sessions.filter((session) => session.id !== sessionId)
      if (remaining.length === 0) {
        const replacement = createSession()
        return { sessions: [replacement], activeSessionId: replacement.id }
      }
      const activeSessionId =
        prev.activeSessionId === sessionId
          ? sortByActivity(remaining)[0]!.id
          : prev.activeSessionId
      return { sessions: remaining, activeSessionId }
    })
  }, [])

  const appendMessages = useCallback((sessionId: string, messages: ChatMessage[]) => {
    if (messages.length === 0) return
    const now = new Date().toISOString()
    setState((prev) => {
      if (!prev.sessions.some((session) => session.id === sessionId)) return prev
      return {
        ...prev,
        sessions: prev.sessions.map((session) => {
          if (session.id !== sessionId) return session
          const nextMessages = [...session.messages, ...messages]
          const firstUser = nextMessages.find((message) => message.role === "user")
          const title =
            session.title === NEW_CHAT_TITLE && firstUser
              ? deriveSessionTitle(firstUser.content)
              : session.title
          return { ...session, title, messages: nextMessages, updatedAt: now }
        }),
      }
    })
  }, [])

  const updateMessage = useCallback(
    (sessionId: string, messageId: string, updater: (message: ChatMessage) => ChatMessage) => {
      const now = new Date().toISOString()
      setState((prev) => {
        if (!prev.sessions.some((session) => session.id === sessionId)) return prev
        return {
          ...prev,
          sessions: prev.sessions.map((session) => {
            if (session.id !== sessionId) return session
            if (!session.messages.some((message) => message.id === messageId)) return session
            return {
              ...session,
              messages: session.messages.map((message) =>
                message.id === messageId ? updater(message) : message,
              ),
              updatedAt: now,
            }
          }),
        }
      })
    },
    [],
  )

  const getSession = useCallback(
    (sessionId: string) => stateRef.current.sessions.find((session) => session.id === sessionId),
    [],
  )

  const value = useMemo<SessionContextValue>(() => {
    const sessions = sortByActivity(state.sessions)
    const activeSession =
      state.sessions.find((session) => session.id === state.activeSessionId) ?? sessions[0]!
    return {
      sessions,
      activeSessionId: activeSession.id,
      activeSession,
      createNewSession,
      selectSession,
      deleteSession,
      appendMessages,
      updateMessage,
      getSession,
    }
  }, [
    state,
    createNewSession,
    selectSession,
    deleteSession,
    appendMessages,
    updateMessage,
    getSession,
  ])

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
