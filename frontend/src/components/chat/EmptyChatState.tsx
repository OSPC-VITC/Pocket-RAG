import { FilePlus2, RefreshCw } from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"

const SUGGESTED_PROMPTS = [
  {
    label: "Overview",
    prompt: "Summarize the key points across these documents.",
  },
  {
    label: "Details",
    prompt: "What are the most important requirements, obligations, or findings?",
  },
  {
    label: "Facts",
    prompt: "List the key dates, numbers, and definitions mentioned in the sources.",
  },
  {
    label: "Compare",
    prompt: "Compare what the documents say about the main topic and note any differences.",
  },
] as const

export interface EmptyChatStateProps {
  pending: boolean
  onPrompt: (prompt: string) => void
}

/** First-run state for a conversation without messages. */
export function EmptyChatState({ pending, onPrompt }: EmptyChatStateProps) {
  const { documents, loaded, loading, error, refreshDocuments } = useDocuments()
  const { health } = useBackend()

  const offline = health.state === "offline" || health.state === "not_ready"
  const noDocuments = loaded && documents.length === 0 && !error

  return (
    <div className="chat-empty">
      <p className="chat-empty__eyebrow">Grounded answers · local workspace</p>
      <h1 className="chat-empty__title">
        Ask your <em>documents.</em>
      </h1>
      <p className="chat-empty__text">
        Add sources to this conversation, then ask in plain language. Pocket-RAG searches only
        this workspace&apos;s files and shows the passages behind each answer.
      </p>

      {loading && !loaded ? (
        <p className="msg-meta" role="status" aria-live="polite">
          Loading this workspace&apos;s documents…
        </p>
      ) : error && documents.length === 0 ? (
        <div className="banner banner--error w-full max-w-xl" role="alert">
          <div className="banner__body">
            <p className="banner__title">Could not load this workspace&apos;s documents</p>
            <p className="mt-0.5">{error}</p>
            <button
              type="button"
              className="btn btn--secondary btn--sm mt-2"
              onClick={() => void refreshDocuments()}
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Retry
            </button>
          </div>
        </div>
      ) : noDocuments ? (
        <div className="banner banner--warn w-full max-w-xl" role="status">
          <FilePlus2 className="banner__icon size-4" aria-hidden="true" />
          <div className="banner__body">
            <p className="banner__title">No documents in this workspace yet</p>
            <p className="mt-0.5">
              Upload a PDF, Word, text, Markdown, CSV or Excel file to start asking grounded
              questions.
            </p>
            <a href="#/app/knowledge" className="btn btn--primary btn--sm mt-2.5">
              <FilePlus2 className="size-3.5" aria-hidden="true" />
              Add documents
            </a>
          </div>
        </div>
      ) : loaded ? (
        <div className="w-full">
          <p className="side-section__title mb-2.5 px-0.5">Try asking</p>
          <div className="prompt-grid">
            {SUGGESTED_PROMPTS.map((item) => (
              <button
                key={item.label}
                type="button"
                className="prompt-card"
                onClick={() => onPrompt(item.prompt)}
                disabled={pending || offline}
              >
                <span className="prompt-card__label">{item.label}</span>
                <span>{item.prompt}</span>
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {offline && loaded ? (
        <p className="text-[0.76rem] leading-relaxed text-paper-dim">
          The backend is offline, so suggested questions are paused. You can still browse your
          knowledge base.
        </p>
      ) : null}
    </div>
  )
}
