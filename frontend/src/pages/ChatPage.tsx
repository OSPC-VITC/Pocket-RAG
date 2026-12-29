import { ArrowDown } from "lucide-react"
import { useCallback, useEffect, useRef, useState } from "react"

import { ChatInput } from "@/components/chat/ChatInput"
import { ChatMessageItem } from "@/components/chat/ChatMessage"
import { EmptyChatState } from "@/components/chat/EmptyChatState"
import { SuggestionChips } from "@/components/chat/SuggestionChips"
import { useSessions } from "@/context/session-context"
import { useDocuments } from "@/hooks/useDocuments"
import { useChat } from "@/hooks/useChat"
import { shortId } from "@/lib/format"
import { cn } from "@/lib/utils"

/** Conversation workspace: empty state or scrollable thread plus anchored composer. */
export function ChatPage() {
  const { activeSession, activeSessionId } = useSessions()
  const { documents, loaded } = useDocuments()
  const { isPending, send, regenerate, stop } = useChat(activeSessionId)

  const threadRef = useRef<HTMLDivElement>(null)
  const atBottomRef = useRef(true)
  const [atBottom, setAtBottom] = useState(true)

  const messages = activeSession.messages
  const lastMessage = messages[messages.length - 1]
  const lastContent = lastMessage?.content ?? ""
  const lastStatus = lastMessage?.status ?? ""

  const scrollToBottom = useCallback((smooth: boolean) => {
    const element = threadRef.current
    if (!element) return
    const top = element.scrollHeight
    if (!smooth) {
      element.scrollTop = top
      return
    }
    try {
      if (typeof element.scrollTo === "function") {
        element.scrollTo({ top, behavior: "smooth" })
        return
      }
    } catch {
      // fall through to direct scrollTop assignment
    }
    element.scrollTop = top
  }, [])

  // Jump straight to the latest message when switching conversations.
  useEffect(() => {
    atBottomRef.current = true
    setAtBottom(true)
    scrollToBottom(false)
  }, [activeSessionId, scrollToBottom])

  // Follow the response while the reader is already at the bottom.
  useEffect(() => {
    if (atBottomRef.current) scrollToBottom(true)
  }, [activeSessionId, messages.length, lastContent, lastStatus, scrollToBottom])

  const handleScroll = () => {
    const element = threadRef.current
    if (!element) return
    const distance = element.scrollHeight - element.scrollTop - element.clientHeight
    const bottom = distance < 96
    atBottomRef.current = bottom
    setAtBottom(bottom)
  }

  const handleSend = (query: string) => {
    atBottomRef.current = true
    setAtBottom(true)
    void send(query)
  }

  return (
    <section className="glass-panel chat-panel" aria-label="Chat workspace">
      {messages.length > 0 ? (
        <header className="chat-panel__head">
          <div className="chat-panel__heading">
            <h1 className="chat-panel__title" title={activeSession.title}>
              {activeSession.title}
            </h1>
            <p className="chat-panel__meta">
              {loaded
                ? `${documents.length} document${documents.length === 1 ? "" : "s"} in this workspace`
                : "Loading workspace documents…"}
            </p>
          </div>
          <span className="chat-panel__workspace" title={`Workspace ID: ${activeSession.id}`}>
            Workspace {shortId(activeSession.id, 8)}
          </span>
        </header>
      ) : null}

      <div className="chat-panel__stage">
        <div
          ref={threadRef}
          className="chat-thread"
          role="log"
          aria-label="Conversation messages"
          aria-live="polite"
          aria-relevant="additions text"
          onScroll={handleScroll}
        >
          <div
            className={cn(
              "chat-thread__inner",
              messages.length === 0 && "chat-thread__inner--empty",
            )}
          >
            {messages.length === 0 ? (
              <EmptyChatState />
            ) : (
              messages.map((message) => (
                <ChatMessageItem
                  key={message.id}
                  message={message}
                  pending={isPending}
                  onRegenerate={(messageId) => void regenerate(messageId)}
                />
              ))
            )}
          </div>
        </div>

        {!atBottom && messages.length > 0 ? (
          <button
            type="button"
            className="scroll-bottom"
            onClick={() => {
              atBottomRef.current = true
              setAtBottom(true)
              scrollToBottom(true)
            }}
            aria-label="Scroll to latest message"
          >
            <ArrowDown className="size-3.5" aria-hidden="true" />
            Latest
          </button>
        ) : null}
      </div>

      <div className="chat-dock">
        <SuggestionChips pending={isPending} onPrompt={handleSend} />
        <ChatInput
          sessionId={activeSessionId}
          pending={isPending}
          hideEmptyDocsNotice={messages.length === 0}
          onSend={handleSend}
          onStop={stop}
        />
      </div>
    </section>
  )
}
