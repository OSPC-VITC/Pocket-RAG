import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react"

import { useBackend } from "@/context/backend-context"
import { ChatContext, type ChatContextValue } from "@/context/chat-context"
import { useSessions } from "@/context/session-context"
import { createId } from "@/lib/id"
import { chatApi } from "@/services/api/chat"
import { isAbortError, toApiError } from "@/services/api/client"
import { workspaceIdForSession } from "@/services/api/sessions"
import type { ChatMessage, MessageError } from "@/types/chat"

function describeChatError(error: unknown): MessageError {
  const apiError = toApiError(error)
  let message = apiError.message
  if (apiError.code === "configuration_error") {
    message = `${apiError.message} Check the backend generation configuration (for example GROQ_API_KEY) and try again.`
  } else if (apiError.code === "network_error") {
    message = `${apiError.message} Check that the backend is running.`
  } else if (apiError.code === "guardrail_blocked") {
    const reason =
      typeof apiError.details?.reason === "string" && apiError.details.reason !== "ok"
        ? ` (${apiError.details.reason})`
        : ""
    message = `${apiError.message}${reason}`
  }
  return {
    message,
    code: apiError.code,
    status: apiError.status ?? undefined,
    requestId: apiError.requestId,
    retryable: apiError.retryable || apiError.isNetwork || apiError.isTimeout || apiError.status === null,
  }
}

const ABORTED_ERROR: MessageError = {
  message: "Generation was stopped before an answer arrived. Regenerate the response to try again.",
  code: "aborted",
  retryable: true,
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const { appendMessages, updateMessage, getSession, sessions } = useSessions()
  const { refreshHealth } = useBackend()
  const [pendingBySession, setPendingBySession] = useState<Record<string, boolean>>({})
  const controllers = useRef(new Map<string, AbortController>())
  const pendingRef = useRef(new Set<string>())

  const runCompletion = useCallback(
    async (sessionId: string, messageId: string, query: string): Promise<void> => {
      controllers.current.get(sessionId)?.abort()
      const controller = new AbortController()
      controllers.current.set(sessionId, controller)
      pendingRef.current.add(sessionId)
      setPendingBySession((prev) => ({ ...prev, [sessionId]: true }))

      try {
        // One stateless request per turn. No history from any session is sent;
        // the workspace filter keeps retrieval inside this session's documents.
        const result = await chatApi.chat(
          {
            query,
            mode: "hybrid",
            filters: { workspace_id: workspaceIdForSession(sessionId) },
          },
          { signal: controller.signal },
        )
        updateMessage(sessionId, messageId, (message) => ({
          ...message,
          status: "complete",
          content: result.answer,
          result,
          error: undefined,
          createdAt: new Date().toISOString(),
        }))
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          updateMessage(sessionId, messageId, (message) => ({
            ...message,
            status: "error",
            content: "",
            result: undefined,
            error: ABORTED_ERROR,
          }))
        } else {
          const messageError = describeChatError(error)
          updateMessage(sessionId, messageId, (message) => ({
            ...message,
            status: "error",
            content: "",
            result: undefined,
            error: messageError,
          }))
          const apiError = toApiError(error)
          if (apiError.isNetwork || apiError.isTimeout) void refreshHealth()
        }
      } finally {
        if (controllers.current.get(sessionId) === controller) controllers.current.delete(sessionId)
        pendingRef.current.delete(sessionId)
        setPendingBySession((prev) => ({ ...prev, [sessionId]: false }))
      }
    },
    [refreshHealth, updateMessage],
  )

  const sendMessage = useCallback(
    async (sessionId: string, rawQuery: string): Promise<void> => {
      const query = rawQuery.trim()
      if (!query || pendingRef.current.has(sessionId)) return
      if (!getSession(sessionId)) return
      const timestamp = new Date().toISOString()
      const userMessage: ChatMessage = {
        id: createId("msg"),
        role: "user",
        content: query,
        createdAt: timestamp,
        status: "complete",
      }
      const assistantId = createId("msg")
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        createdAt: timestamp,
        status: "pending",
        query,
      }
      appendMessages(sessionId, [userMessage, assistantMessage])
      await runCompletion(sessionId, assistantId, query)
    },
    [appendMessages, getSession, runCompletion],
  )

  const regenerateMessage = useCallback(
    async (sessionId: string, messageId: string): Promise<void> => {
      if (pendingRef.current.has(sessionId)) return
      const session = getSession(sessionId)
      if (!session) return
      const index = session.messages.findIndex((message) => message.id === messageId)
      const message = index >= 0 ? session.messages[index] : undefined
      if (!message || message.role !== "assistant") return
      let query = message.query
      if (!query) {
        for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
          const previous = session.messages[cursor]
          if (previous?.role === "user") {
            query = previous.content
            break
          }
        }
      }
      if (!query) return
      updateMessage(sessionId, messageId, (current) => ({
        ...current,
        status: "pending",
        content: "",
        result: undefined,
        error: undefined,
        query,
        createdAt: new Date().toISOString(),
      }))
      await runCompletion(sessionId, messageId, query)
    },
    [getSession, runCompletion, updateMessage],
  )

  const stopGeneration = useCallback((sessionId: string) => {
    controllers.current.get(sessionId)?.abort()
  }, [])

  useEffect(() => {
    const liveIds = new Set(sessions.map((session) => session.id))
    for (const [sessionId, controller] of controllers.current.entries()) {
      if (!liveIds.has(sessionId)) controller.abort()
    }
  }, [sessions])

  useEffect(() => {
    const activeControllers = controllers.current
    return () => {
      for (const controller of activeControllers.values()) controller.abort()
    }
  }, [])

  const value = useMemo<ChatContextValue>(
    () => ({ pendingBySession, sendMessage, regenerateMessage, stopGeneration }),
    [pendingBySession, sendMessage, regenerateMessage, stopGeneration],
  )

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>
}
