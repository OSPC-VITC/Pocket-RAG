export type DocumentStatusValue = "uploading" | "processing" | "indexed" | "failed"

export interface DocumentRecord {
  document_id: string
  filename: string
  file_type: string
  extension: string
  content_hash: string
  size_bytes: number
  upload_time: string
  updated_at: string
  page_count?: number | null
  sheet_names: string[]
  chunk_count: number
  status: string
  metadata: Record<string, unknown>
}

export interface DocumentListResponse {
  items: DocumentRecord[]
  total: number
  limit: number
  offset: number
}

export interface IngestionResult {
  status: "ingested" | "duplicate"
  document: DocumentRecord
  chunk_count: number
  timings_ms: Record<string, number>
}

export interface BatchItemError {
  code: string
  message: string
  details?: Record<string, unknown> | null
}

export interface BatchIngestItem {
  filename: string
  status: "ingested" | "duplicate" | "failed"
  document_id?: string | null
  chunk_count?: number | null
  timings_ms?: Record<string, number>
  error?: BatchItemError | null
}

export interface BatchIngestResponse {
  total: number
  ingested: number
  duplicates: number
  failed: number
  items: BatchIngestItem[]
}

export interface ReindexResult {
  status: "reindexed"
  document: DocumentRecord
  chunk_count: number
  timings_ms: Record<string, number>
}

export interface DeleteResult {
  document_id: string
  deleted_vectors: number
  deleted_bm25_entries: number
  file_deleted: boolean
}

export interface UploadTask {
  id: string
  filename: string
  sizeBytes: number
  progress: number
  status: DocumentStatusValue
  error?: string
  documentId?: string
  file?: File
  startedAt: number
}

export interface PublicConfig {
  service: string
  version: string
  api_v1_prefix: string
  max_upload_size_mb: number
  max_upload_size_bytes: number
  allowed_extensions: string[]
  max_batch_files: number
  max_query_length: number
  max_context_tokens: number
  retrieval_modes: string[]
  reranker_enabled: boolean
  streaming_supported: boolean
  session_history_supported: boolean
  workspace_scoping_supported: boolean
}

export interface ComponentCheck {
  ok: boolean
  required: boolean
  details: Record<string, unknown>
}

export interface ReadinessResponse {
  status: "ready" | "not_ready"
  service: string
  version: string
  degraded: boolean
  checks: Record<string, ComponentCheck>
}

export type BackendHealthState = "checking" | "ready" | "degraded" | "not_ready" | "offline"

export interface BackendHealth {
  state: BackendHealthState
  readiness: ReadinessResponse | null
  message?: string
  checkedAt: number | null
}
