import { Link2, X } from "lucide-react"
import { Popover } from "radix-ui"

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

interface SourceEntry {
  key: string
  filename: string
  location?: string
  excerpt: string
  source?: RetrievedChunk
  citation?: Citation
  documentId?: string
  chunkId?: string
  extras: string[]
  chunkIndex?: number
}

function buildEntries(sources: RetrievedChunk[], citations: Citation[]): SourceEntry[] {
  const count = Math.max(sources.length, citations.length)
  return Array.from({ length: count }, (_, index) => {
    const source = sources[index]
    const citation = citations[index]
    const metadata = source?.metadata ?? {}
    const filename =
      citation?.filename ||
      citation?.title ||
      metaText(metadata, ["source_filename", "filename", "title"]) ||
      "Untitled source"
    const page = citation?.page_number ?? metaNumber(metadata, ["page_number", "page"])
    const sheet = citation?.sheet_name ?? metaText(metadata, ["sheet_name"])
    const section = citation?.section ?? metaText(metadata, ["section"])
    const locationParts: string[] = []
    if (typeof page === "number") locationParts.push(`Page ${page}`)
    if (sheet) locationParts.push(`Sheet ${sheet}`)
    if (section) locationParts.push(`Section ${section}`)
    return {
      key: source?.chunk_id ?? citation?.chunk_id ?? `source-${index}`,
      filename,
      location: locationParts.length > 0 ? locationParts.join(" · ") : undefined,
      excerpt: citation?.snippet || source?.text || "",
      source,
      citation,
      documentId: citation?.document_id || source?.document_id,
      chunkId: source?.chunk_id ?? citation?.chunk_id,
      extras: source ? scoreParts(source) : [],
      chunkIndex: metaNumber(metadata, ["chunk_index"]),
    }
  })
}

export interface SourceReferencesProps {
  sources: RetrievedChunk[]
  citations?: Citation[]
}

/**
 * Compact source pills for an assistant answer. Pills show only the filename
 * and location metadata actually returned by the backend; clicking one opens
 * the real excerpt, scores and identifiers.
 */
export function SourceReferences({ sources, citations = [] }: SourceReferencesProps) {
  const entries = buildEntries(sources, citations)
  if (entries.length === 0) return null

  return (
    <div className="source-refs">
      <p className="source-refs__label">
        Based on your documents ({entries.length} source{entries.length === 1 ? "" : "s"} cited):
      </p>
      <div className="source-pills">
        {entries.map((entry, index) => (
          <Popover.Root key={entry.key}>
            <Popover.Trigger asChild>
              <button
                type="button"
                className="source-pill"
                aria-label={`Source ${index + 1}: ${entry.filename}${entry.location ? `, ${entry.location}` : ""}`}
              >
                <Link2 className="source-pill__icon" aria-hidden="true" />
                <span className="source-pill__name">{entry.filename}</span>
                {entry.location ? (
                  <span className="source-pill__loc"> · {entry.location}</span>
                ) : null}
              </button>
            </Popover.Trigger>
            <Popover.Portal>
              <Popover.Content
                className="source-pop"
                align="start"
                side="top"
                sideOffset={8}
                collisionPadding={12}
              >
                <div className="source-pop__head">
                  <span className="source-pop__index" aria-hidden="true">
                    {index + 1}
                  </span>
                  <div className="source-pop__titlewrap">
                    <p className="source-pop__title">{entry.filename}</p>
                    {entry.location ? <p className="source-pop__loc">{entry.location}</p> : null}
                  </div>
                  <Popover.Close asChild>
                    <button
                      type="button"
                      className="icon-btn icon-btn--sm"
                      aria-label="Close source details"
                    >
                      <X className="size-3.5" aria-hidden="true" />
                    </button>
                  </Popover.Close>
                </div>

                {entry.excerpt ? (
                  <blockquote className="source-pop__excerpt">{entry.excerpt}</blockquote>
                ) : (
                  <p className="source-pop__empty">No excerpt was returned for this source.</p>
                )}

                <dl className="source-pop__meta">
                  {entry.source ? (
                    <div className="source-pop__row">
                      <dt>Score</dt>
                      <dd>{formatScore(entry.source.score)}</dd>
                    </div>
                  ) : null}
                  {entry.extras.length > 0 ? (
                    <div className="source-pop__row">
                      <dt>Signals</dt>
                      <dd>{entry.extras.join(" · ")}</dd>
                    </div>
                  ) : null}
                  {entry.chunkIndex !== undefined ? (
                    <div className="source-pop__row">
                      <dt>Chunk index</dt>
                      <dd>{entry.chunkIndex}</dd>
                    </div>
                  ) : null}
                  {entry.chunkId ? (
                    <div className="source-pop__row">
                      <dt>Chunk ID</dt>
                      <dd className="font-mono text-[0.7rem]">{shortId(entry.chunkId, 14)}</dd>
                    </div>
                  ) : null}
                  {entry.documentId ? (
                    <div className="source-pop__row">
                      <dt>Document ID</dt>
                      <dd className="font-mono text-[0.7rem]">{shortId(entry.documentId, 14)}</dd>
                    </div>
                  ) : null}
                </dl>
              </Popover.Content>
            </Popover.Portal>
          </Popover.Root>
        ))}
      </div>
    </div>
  )
}
