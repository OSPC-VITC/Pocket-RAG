import type {
  BatchIngestResponse,
  DeleteResult,
  DocumentListResponse,
  DocumentRecord,
  IngestionResult,
  ReindexResult,
} from "@/types/document"
import { apiFetch, ENDPOINTS, uploadWithProgress, type UploadOptions } from "./client"

export interface ListDocumentsParams {
  limit?: number
  offset?: number
  signal?: AbortSignal
}

function workspaceMetadata(workspaceId: string): string {
  return JSON.stringify({ workspace_id: workspaceId })
}

/**
 * Document API. Every upload carries a workspace_id in metadata, and listings
 * are requested with ?workspace_id=... so documents never leak across sessions.
 */
export const documentsApi = {
  list(workspaceId: string, params: ListDocumentsParams = {}): Promise<DocumentListResponse> {
    const search = new URLSearchParams({
      workspace_id: workspaceId,
      limit: String(params.limit ?? 200),
      offset: String(params.offset ?? 0),
    })
    return apiFetch<DocumentListResponse>(`${ENDPOINTS.documents}?${search.toString()}`, {
      signal: params.signal,
      timeoutMs: 20_000,
    })
  },

  get(documentId: string): Promise<DocumentRecord> {
    return apiFetch<DocumentRecord>(ENDPOINTS.document(documentId), { timeoutMs: 20_000 })
  },

  upload(
    file: File,
    workspaceId: string,
    options: UploadOptions = {},
  ): Promise<IngestionResult> {
    const form = new FormData()
    form.append("file", file, file.name)
    form.append("metadata", workspaceMetadata(workspaceId))
    return uploadWithProgress<IngestionResult>(ENDPOINTS.ingest, form, options)
  },

  ingestBatch(
    files: File[],
    workspaceId: string,
    options: UploadOptions = {},
  ): Promise<BatchIngestResponse> {
    const form = new FormData()
    for (const file of files) form.append("files", file, file.name)
    form.append("metadata", workspaceMetadata(workspaceId))
    return uploadWithProgress<BatchIngestResponse>(ENDPOINTS.ingestBatch, form, options)
  },

  remove(documentId: string): Promise<DeleteResult> {
    return apiFetch<DeleteResult>(ENDPOINTS.document(documentId), {
      method: "DELETE",
      timeoutMs: 30_000,
    })
  },

  reindex(documentId: string): Promise<ReindexResult> {
    return apiFetch<ReindexResult>(ENDPOINTS.reindex(documentId), {
      method: "POST",
      timeoutMs: 300_000,
    })
  },
}
