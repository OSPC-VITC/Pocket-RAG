import type { PublicConfig } from "@/types/document"
import { apiFetch, ENDPOINTS } from "./client"

/**
 * Defaults mirror documented backend defaults and are only used when
 * GET /api/v1/config is unreachable. The UI labels them as fallback values.
 */
export const DEFAULT_PUBLIC_CONFIG: PublicConfig = {
  service: "Pocket-RAG",
  version: "",
  api_v1_prefix: "/api/v1",
  max_upload_size_mb: 20,
  max_upload_size_bytes: 20 * 1024 * 1024,
  allowed_extensions: [".pdf", ".docx", ".txt", ".md", ".markdown", ".csv", ".xlsx", ".xls"],
  max_batch_files: 20,
  max_query_length: 2000,
  max_context_tokens: 3000,
  retrieval_modes: ["hybrid", "semantic", "bm25"],
  reranker_enabled: true,
  streaming_supported: false,
  session_history_supported: false,
  workspace_scoping_supported: true,
}

export const configApi = {
  get(): Promise<PublicConfig> {
    return apiFetch<PublicConfig>(ENDPOINTS.config, { timeoutMs: 8_000 })
  },
}
