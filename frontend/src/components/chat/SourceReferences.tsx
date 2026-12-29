import { ChevronRight } from "lucide-react"
import { useId, useState } from "react"

import { formatScore, shortId } from "@/lib/format"
import type { Citation, RetrievedChunk } from "@/types/chat"

function metaNumber(metadata: Record<string, unknown>, keys: string[]): number | undefined {
  for (const key of keys) {
    const value = metadata[key]
    if (typeof value === "number" && Number.isFinite(value)) return value
  }
  return undefined
}

function metaText(metadata: Record<string, unknown>, keys: string[]): string | undefined {
  for (const key of keys) {
    const value = metadata[key]
    if (typeof value === "string" && value.trim()) return value.trim()
  }
  return undefined
}

function scoreParts(source: RetrievedChunk): string[] {
  const parts: string[] = []
  if (typeof source.semantic_score === "number") parts.push(`semantic ${formatScore(source.semantic_score)}`)
  if (typeof source.bm25_score === "number") parts.push(`bm25 ${formatScore(source.bm25_score)}`)
  if (typeof source.rerank_score === "number") parts.push(`rerank ${formatScore(source.rerank_score)}`)
  return parts
}

export interface SourceReferencesProps {
  sources: RetrievedChunk[]
  citations?: Citation[]
}

/**
 * Collapsible source list for an assistant answer. Uses the citation record
 * when present and falls back to the retrieved chunk metadata.
 */
export function SourceReferences({ sources, citations = [] }: SourceReferencesProps) {
  const [open, setOpen] = useState(false)
  const listId = useId()
  const count = Math.max(sources.length, citations.length)
  if (count === 0) return null

  const entries = Array.from({ length: count }, (_, index) => {
    const source = sources[index]
    const citation = citations[index]
    const metadata = source?.metadata ?? {}
    return { source, citation, metadata, index }
  })

  return (
    <div className="sources">
      <button
        type="button"
        className="sources__toggle"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={listId}
      >
        <ChevronRight className="size-3.5" aria-hidden="true" />
        <span className="sources__label">Sources</span>
        <span className="count-badge">{count}</span>
        <span className="sources__hint">{open ? "Hide" : "Show"}</span>
      </button>

      {open ? (
        <ul id={listId} className="sources__list" aria-label={`${count} source${count === 1 ? "" : "s"}`}>
          {entries.map(({ source, citation, metadata, index }) => {
            const filename =
              citation?.filename ||
              citation?.title ||
              metaText(metadata, ["source_filename", "filename", "title"]) ||
              "Untitled source"
            const page = citation?.page_number ?? metaNumber(metadata, ["page_number", "page"])
            const sheet = citation?.sheet_name ?? metaText(metadata, ["sheet_name"])
            const section = citation?.section ?? metaText(metadata, ["section"])
            const locationParts: string[] = []
            if (page !== undefined && page !== null) locationParts.push(`Page ${page}`)
            if (sheet) locationParts.push(`Sheet ${sheet}`)
            if (section) locationParts.push(`Section ${section}`)
            const excerpt = citation?.snippet || source?.text || "No excerpt returned."
            const docId = citation?.document_id || source?.document_id
            const chunkIndex = metaNumber(metadata, ["chunk_index"])
            const extras = source ? scoreParts(source) : []
            const location =
              locationParts.length > 0
                ? locationParts.join(" · ")
                : chunkIndex !== undefined
                  ? `Chunk ${chunkIndex + 1}`
                  : "Location not reported"

            return (
              <li key={source?.chunk_id ?? citation?.chunk_id ?? index} className="source-card">
                <div className="source-card__head">
                  <span className="source-card__index" aria-hidden="true">
                    {index + 1}
                  </span>
                  <div className="source-card__titlewrap">
                    <p className="source-card__title" title={filename}>
                      {filename}
                    </p>
                    <p className="source-card__loc">{location}</p>
                  </div>
                  {source ? (
                    <span
                      className="source-card__score"
                      title={extras.length > 0 ? extras.join(" · ") : "Retrieval score"}
                    >
                      score {formatScore(source.score)}
                    </span>
                  ) : null}
                </div>
                <p className="source-card__excerpt">{excerpt}</p>
                <div className="source-card__footer">
                  {source ? <span>chunk {shortId(source.chunk_id, 10)}</span> : null}
                  {docId ? <span>document {shortId(docId, 10)}</span> : null}
                  {extras.map((extra) => (
                    <span key={extra}>{extra}</span>
                  ))}
                </div>
              </li>
            )
          })}
        </ul>
      ) : null}
    </div>
  )
}
