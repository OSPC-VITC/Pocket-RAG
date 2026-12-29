import { Sparkles } from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { isIndexedStatus } from "@/lib/health"
import { ROUTES } from "@/lib/router"
import type { DocumentRecord } from "@/types/document"

interface Suggestion {
  label: string
  prompt: string
}

function baseName(filename: string): string {
  const dot = filename.lastIndexOf(".")
  const base = dot > 0 ? filename.slice(0, dot) : filename
  return base.length > 22 ? `${base.slice(0, 21)}…` : base
}

function shortName(filename: string): string {
  return filename.length > 26 ? `${filename.slice(0, 25)}…` : filename
}

/**
 * Build compact suggestions from the actual indexed documents in this
 * workspace. Topic hints only look at filenames; every prompt is a real
 * question sent to the RAG chat endpoint.
 */
function buildSuggestions(documents: DocumentRecord[]): Suggestion[] {
  const ready = documents.filter((doc) => isIndexedStatus(doc.status))
  const pool = ready.length > 0 ? ready : documents
  if (pool.length === 0) return []

  const suggestions: Suggestion[] = []
  const seen = new Set<string>()
  const push = (label: string, prompt: string) => {
    const key = prompt.toLowerCase()
    if (suggestions.length >= 4 || seen.has(key)) return
    seen.add(key)
    suggestions.push({ label, prompt })
  }

  const findByKeyword = (keywords: string[]): DocumentRecord | undefined =>
    pool.find((doc) => keywords.some((keyword) => doc.filename.toLowerCase().includes(keyword)))

  const setupDoc = findByKeyword(["setup", "install", "readme", "getting-started"])
  if (setupDoc) {
    push("Explain local setup", `Explain the local setup described in ${setupDoc.filename}.`)
  }
  const architectureDoc = findByKeyword(["architect", "design", "system", "overview"])
  if (architectureDoc) {
    push(
      "Summarize architectural layers",
      `Summarize the architectural layers described in ${architectureDoc.filename}.`,
    )
  }
  const featuresDoc = findByKeyword(["feature"])
  if (featuresDoc) {
    push("Summarize key features", `Summarize the key features in ${featuresDoc.filename}.`)
  }

  for (const doc of pool) {
    const base = baseName(doc.filename)
    push(`Summarize ${base}`, `Summarize the key points in ${doc.filename}.`)
    push(`Key topics in ${base}`, `What are the main topics covered in ${doc.filename}?`)
    if (suggestions.length >= 4) break
  }

  if (pool.length >= 2 && suggestions.length < 4) {
    const [first, second] = pool
    if (first && second) {
      push(
        "Compare top documents",
        `Compare ${shortName(first.filename)} and ${shortName(second.filename)} and note the main differences.`,
      )
    }
  }

  return suggestions.slice(0, 4)
}

export interface SuggestionChipsProps {
  pending: boolean
  onPrompt: (prompt: string) => void
}

/** Compact horizontally scrollable suggested-question row above the composer. */
export function SuggestionChips({ pending, onPrompt }: SuggestionChipsProps) {
  const { documents, loaded } = useDocuments()
  const { health } = useBackend()

  if (!loaded) return null
  const offline = health.state === "offline" || health.state === "not_ready" || health.state === "checking"

  if (documents.length === 0) {
    return (
      <div className="suggestions suggestions--empty" aria-label="Suggested questions">
        <a href={ROUTES.knowledge} className="suggestion-chip suggestion-chip--link">
          <Sparkles className="suggestion-chip__icon" aria-hidden="true" />
          <span>Add documents to get suggested questions</span>
        </a>
      </div>
    )
  }

  const suggestions = buildSuggestions(documents)
  if (suggestions.length === 0) return null

  return (
    <div className="suggestions" role="group" aria-label="Suggested questions">
      {suggestions.map((suggestion) => (
        <button
          key={suggestion.prompt}
          type="button"
          className="suggestion-chip"
          onClick={() => onPrompt(suggestion.prompt)}
          disabled={pending || offline}
          title={pending ? "Wait for the current answer" : offline ? "Backend unavailable" : suggestion.prompt}
        >
          <Sparkles className="suggestion-chip__icon" aria-hidden="true" />
          <span>{suggestion.label}</span>
        </button>
      ))}
    </div>
  )
}
