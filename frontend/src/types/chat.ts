export type RetrievalMode = "hybrid" | "semantic" | "bm25"

export interface Citation {
  chunk_id: string
  document_id: string
  filename: string
  title?: string | null
  page_number?: number | null
  sheet_name?: string | null
  section?: string | null
  snippet: string
}

export interface RetrievedChunk {
  chunk_id: string
  document_id: string
  text: string
  metadata: Record<string, unknown>
  score: number
  source: string
  semantic_score?: number | null
  bm25_score?: number | null
  rrf_score?: number | null
  rerank_score?: number | null
  ranks?: Record<string, number>
  scores?: Record<string, number>
}

export interface RetrievalMetadata {
  mode?: RetrievalMode | string
  reranked?: boolean
  rerank_model?: string | null
  rerank_error?: string | null
  counts?: Record<string, number>
  timings_ms?: Record<string, number>
}

export interface ContextMetadata {
  kept_count?: number
  dropped_count?: number
  dropped_reasons?: Record<string, number>
  estimated_tokens?: number
  truncated?: boolean
  sanitized_count?: number
}

export interface GenerationMetadata {
  provider?: string
  model?: string
  parsed?: boolean
  parse_error?: string | null
  usage?: {
    prompt_tokens?: number
    completion_tokens?: number
    total_tokens?: number
  }
  latency_ms?: number
  attempts?: number
  finish_reason?: string | null
}

export interface ChatResultMetadata {
  prompt_version?: string
  retrieval?: RetrievalMetadata
  context?: ContextMetadata
  generation?: GenerationMetadata
  guardrails?: Array<Record<string, unknown>>
  fallback?: string | null
  trace?: { name?: string; duration_ms?: number }
  [key: string]: unknown
}

export interface ChatResult {
  answer: string
  citations: Citation[]
  sources: RetrievedChunk[]
  insufficient_context: boolean
  grounded: boolean
  metadata: ChatResultMetadata
}

export interface ChatRequest {
  query: string
  mode?: RetrievalMode
  top_k?: number
  filters?: Record<string, unknown>
  rerank?: boolean
  max_context_tokens?: number
}

export interface MessageError {
  message: string
  code?: string
  status?: number
  requestId?: string
  retryable: boolean
}

export type MessageStatus = "pending" | "complete" | "error"

export interface ChatMessage {
  id: string
  role: "user" | "assistant"
  content: string
  createdAt: string
  status: MessageStatus
  query?: string
  result?: ChatResult
  error?: MessageError
}
