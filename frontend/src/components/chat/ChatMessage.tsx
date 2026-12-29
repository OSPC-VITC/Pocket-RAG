import { Check, Copy, Info, RotateCw } from "lucide-react"
import { useEffect, useRef, useState } from "react"

import { MarkdownContent } from "@/components/chat/MarkdownContent"
import { SourceReferences } from "@/components/chat/SourceReferences"
import { useToast } from "@/context/toast-context"
import { copyToClipboard } from "@/lib/clipboard"
import { formatTime } from "@/lib/format"
import type { ChatMessage } from "@/types/chat"

function TypingIndicator() {
  return (
    <div className="typing" role="status" aria-live="polite">
      <span className="typing__dots" aria-hidden="true">
        <span className="typing__dot" />
        <span className="typing__dot" />
        <span className="typing__dot" />
      </span>
      Searching this workspace&apos;s documents…
    </div>
  )
}

interface MessageActionsProps {
  content: string
  pending: boolean
  onRegenerate: () => void
}

function MessageActions({ content, pending, onRegenerate }: MessageActionsProps) {
  const { toast } = useToast()
  const [copied, setCopied] = useState(false)
  const timer = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (timer.current !== null) window.clearTimeout(timer.current)
    }
  }, [])

  const handleCopy = async () => {
    const ok = await copyToClipboard(content)
    if (!ok) {
      toast({
        tone: "error",
        title: "Could not copy the answer",
        description: "Select the text and copy it manually.",
      })
      return
    }
    setCopied(true)
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setCopied(false), 1600)
  }

  return (
    <div className="msg-actions">
      <button
        type="button"
        className="msg-action"
        onClick={() => void handleCopy()}
        aria-label={copied ? "Answer copied" : "Copy answer"}
        title={copied ? "Copied" : "Copy answer"}
      >
        {copied ? (
          <Check className="size-3.5" aria-hidden="true" />
        ) : (
          <Copy className="size-3.5" aria-hidden="true" />
        )}
        <span>{copied ? "Copied" : "Copy"}</span>
      </button>
      <button
        type="button"
        className="msg-action"
        onClick={onRegenerate}
        disabled={pending}
        aria-label="Regenerate answer"
        title="Regenerate answer"
      >
        <RotateCw className="size-3.5" aria-hidden="true" />
        <span>Regenerate</span>
      </button>
    </div>
  )
}

export interface ChatMessageItemProps {
  message: ChatMessage
  pending: boolean
  onRegenerate: (messageId: string) => void
}

export function ChatMessageItem({ message, pending, onRegenerate }: ChatMessageItemProps) {
  if (message.role === "user") {
    return (
      <div className="chat-row chat-row--user">
        <div className="chat-bubble--user">{message.content}</div>
      </div>
    )
  }

  const result = message.result
  const citations = result?.citations ?? []
  const sources = result?.sources ?? []
  const complete = message.status === "complete"

  return (
    <div className="chat-row chat-row--assistant">
      <span className="avatar--assistant" aria-hidden="true">
        P
      </span>
      <div className="chat-body">
        <div className="msg-meta">
          <span className="msg-meta__author">Pocket-RAG</span>
          <span>{message.status === "pending" ? "Working…" : formatTime(message.createdAt)}</span>
          {complete && result?.grounded ? <span className="chip chip--ok">Grounded</span> : null}
          {complete && result?.insufficient_context ? (
            <span className="chip chip--warn">Limited context</span>
          ) : null}
        </div>

        {message.status === "pending" ? <TypingIndicator /> : null}

        {message.status === "error" && message.error ? (
          <div className="msg-error" role="alert">
            <p>{message.error.message}</p>
            <div className="msg-error__actions">
              <button
                type="button"
                className="msg-action msg-action--error"
                onClick={() => onRegenerate(message.id)}
                disabled={pending}
              >
                <RotateCw className="size-3.5" aria-hidden="true" />
                Regenerate
              </button>
            </div>
            {message.error.requestId ? (
              <p className="msg-error__meta">Request ID {message.error.requestId}</p>
            ) : null}
          </div>
        ) : null}

        {complete ? (
          <>
            {message.content ? <MarkdownContent content={message.content} citations={citations} /> : null}
            {result?.insufficient_context ? (
              <p className="msg-note">
                <Info className="size-3.5" aria-hidden="true" />
                Not enough context in this conversation&apos;s documents to answer fully.
              </p>
            ) : null}
            <SourceReferences sources={sources} citations={citations} />
            {message.content ? (
              <MessageActions
                content={message.content}
                pending={pending}
                onRegenerate={() => onRegenerate(message.id)}
              />
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  )
}
