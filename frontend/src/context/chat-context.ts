import { createContext, useContext } from "react"

export interface ChatContextValue {
  pendingBySession: Record<string, boolean>
  sendMessage: (sessionId: string, query: string) => Promise<void>
  regenerateMessage: (sessionId: string, messageId: string) => Promise<void>
  stopGeneration: (sessionId: string) => void
}

export const ChatContext = createContext<ChatContextValue | null>(null)

export function useChatContext(): ChatContextValue {
  const context = useContext(ChatContext)
  if (!context) throw new Error("useChat must be used inside ChatProvider")
  return context
}
