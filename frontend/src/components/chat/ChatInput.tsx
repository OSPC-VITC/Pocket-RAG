import {
  ArrowUp,
  Library,
  LoaderCircle,
  Paperclip,
  SlidersHorizontal,
  Square,
} from "lucide-react"
import { useEffect, useId, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { ROUTES } from "@/lib/router"
import { cn } from "@/lib/utils"

export interface ChatInputProps {
  sessionId: string
  pending: boolean
  hideEmptyDocsNotice?: boolean
  onSend: (query: string) => void
  onStop: () => void
}

/**
 * Bottom-anchored glass composer. Enter sends, Shift+Enter inserts a newline,
 * and the toolbar exposes real document upload, documents and settings routes.
 */
export function ChatInput({
  sessionId,
  pending,
  hideEmptyDocsNotice = false,
  onSend,
  onStop,
}: ChatInputProps) {
  const { config, health, refreshHealth } = useBackend()
  const { documents, loaded, tasks, uploadFiles } = useDocuments(sessionId)
  const [text, setText] = useState("")
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const inputId = useId()
  const hintId = useId()

  const maxLength = Math.max(1, config.max_query_length)
  const offline =
    health.state === "offline" || health.state === "not_ready" || health.state === "checking"
  const activeUploads = tasks.filter(
    (task) => task.status === "uploading" || task.status === "processing",
  ).length
  const accept = config.allowed_extensions.join(",")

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

  const handleAttach = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ""
    if (files.length > 0) void uploadFiles(files)
  }

  return (
    <div className="composer-wrap">
      {offline && health.state !== "checking" ? (
        <p className="composer__notice" role="status">
          Backend unavailable — answers will fail until it is reachable.{" "}
          <button
            type="button"
            className="composer__notice-action"
            onClick={() => void refreshHealth()}
          >
            Retry connection
          </button>
        </p>
      ) : loaded && documents.length === 0 && !hideEmptyDocsNotice ? (
        <p className="composer__notice">
          No documents in this workspace yet.{" "}
          <a href={ROUTES.knowledge}>Add documents</a> for grounded answers.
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
          placeholder="Type your message here or ask about your documents..."
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKeyDown}
          aria-describedby={hintId}
        />

        <div className="composer__bar">
          <div className="composer__tools">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={accept}
              className="sr-only"
              tabIndex={-1}
              onChange={handleAttach}
              data-testid="composer-file-input"
            />
            <button
              type="button"
              className="composer__tool"
              onClick={() => fileInputRef.current?.click()}
              aria-label="Attach documents to this workspace"
              title="Add documents"
            >
              <Paperclip className="size-[1.05rem]" aria-hidden="true" />
            </button>
            <a
              href={ROUTES.knowledge}
              className="composer__tool"
              aria-label="Open documents"
              title="Documents"
            >
              <Library className="size-[1.05rem]" aria-hidden="true" />
            </a>
            <a
              href={ROUTES.settings}
              className="composer__tool"
              aria-label="Open settings"
              title="Settings"
            >
              <SlidersHorizontal className="size-[1.05rem]" aria-hidden="true" />
            </a>
            {activeUploads > 0 ? (
              <span className="composer__uploading" role="status" aria-live="polite">
                <LoaderCircle className="size-3.5 spinner" aria-hidden="true" />
                Uploading {activeUploads} file{activeUploads === 1 ? "" : "s"}…
              </span>
            ) : null}
          </div>

          <div className="composer__actions">
            <span id={hintId} className="sr-only">
              Enter to send · Shift+Enter for a new line
            </span>
            {text.length > 0 ? (
              <span
                className={cn(
                  "composer__count",
                  text.length >= maxLength && "composer__count--limit",
                )}
                aria-hidden="true"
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
                title="Send message (Enter)"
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
