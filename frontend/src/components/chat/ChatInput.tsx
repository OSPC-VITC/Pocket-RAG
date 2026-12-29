import { ArrowUp, Square } from "lucide-react"
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { cn } from "@/lib/utils"

export interface ChatInputProps {
  sessionId: string
  pending: boolean
  onSend: (query: string) => void
  onStop: () => void
}

/** Sticky composer. Enter sends, Shift+Enter inserts a newline. */
export function ChatInput({ sessionId, pending, onSend, onStop }: ChatInputProps) {
  const { config, health, refreshHealth } = useBackend()
  const { documents, loaded } = useDocuments(sessionId)
  const [text, setText] = useState("")
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const inputId = useId()
  const hintId = useId()

  const maxLength = Math.max(1, config.max_query_length)
  const offline = health.state === "offline" || health.state === "not_ready" || health.state === "checking"

  useEffect(() => {
    setText("")
  }, [sessionId])

  useEffect(() => {
    const element = textareaRef.current
    if (!element) return
    element.style.height = "auto"
    element.style.height = `${Math.min(element.scrollHeight, 192)}px`
  }, [text])

  const submit = () => {
    const query = text.trim()
    if (!query || pending || query.length > maxLength) return
    onSend(query)
    setText("")
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  const placeholder =
    documents.length > 0
      ? "Ask a question about your documents…"
      : "Ask a question about your workspace…"

  return (
    <div className="composer-wrap">
      {offline && health.state !== "checking" ? (
        <p className="composer__notice" role="status">
          Backend unavailable — answers will fail until it is reachable.{" "}
          <button
            type="button"
            className="font-medium text-amber underline underline-offset-2"
            onClick={() => void refreshHealth()}
          >
            Retry connection
          </button>
        </p>
      ) : loaded && documents.length === 0 ? (
        <p className="composer__notice">
          No documents in this workspace yet.{" "}
          <a href="#/app/knowledge">Add documents</a> for grounded answers.
        </p>
      ) : null}

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <label className="sr-only" htmlFor={inputId}>
          Message Pocket-RAG
        </label>
        <textarea
          id={inputId}
          ref={textareaRef}
          className="composer__textarea"
          rows={1}
          value={text}
          maxLength={maxLength}
          placeholder={placeholder}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          aria-describedby={hintId}
        />
        <div className="composer__bar">
          <span id={hintId} className="composer__hint">
            Enter to send · Shift+Enter for a new line
          </span>
          <div className="composer__actions">
            {text.length > 0 ? (
              <span
                className={cn(
                  "composer__count",
                  text.length >= maxLength && "composer__count--limit",
                )}
              >
                {text.length}/{maxLength}
              </span>
            ) : null}
            {pending ? (
              <button
                type="button"
                className="send-btn send-btn--stop"
                onClick={onStop}
                aria-label="Stop generating"
                title="Stop generating"
              >
                <Square className="size-3.5 fill-current" aria-hidden="true" />
              </button>
            ) : (
              <button
                type="submit"
                className="send-btn"
                disabled={text.trim().length === 0}
                aria-label="Send message"
                title="Send message"
              >
                <ArrowUp className="size-4" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </form>
    </div>
  )
}
