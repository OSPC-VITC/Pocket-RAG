import type { ChatMessage } from "@/types/chat"

export interface ChatSession {
  /** Unique conversation id. Also used as the isolated workspace_id for its documents. */
  id: string
  title: string
  createdAt: string
  updatedAt: string
  messages: ChatMessage[]
}
