import { useChatContext } from "@/context/chat-context"

export function useChat(sessionId: string) {
  const context = useChatContext()
  return {
    isPending: context.pendingBySession[sessionId] === true,
    send: (query: string) => context.sendMessage(sessionId, query),
    regenerate: (messageId: string) => context.regenerateMessage(sessionId, messageId),
    stop: () => context.stopGeneration(sessionId),
  }
}
