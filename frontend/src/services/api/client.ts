import { createId } from "@/lib/id"

const RAW_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000"

/** Central API origin. All backend paths are resolved against this value. */
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, "")

export const API_PREFIX = "/api/v1"

export const ENDPOINTS = {
  health: "/health",
  readiness: "/health/ready",
  config: `${API_PREFIX}/config`,
  ingest: `${API_PREFIX}/ingest`,
  ingestBatch: `${API_PREFIX}/ingest/batch`,
  documents: `${API_PREFIX}/documents`,
  document: (documentId: string) => `${API_PREFIX}/documents/${encodeURIComponent(documentId)}`,
  reindex: (documentId: string) => `${API_PREFIX}/documents/${encodeURIComponent(documentId)}/reindex`,
  retrieve: `${API_PREFIX}/retrieve`,
  chat: `${API_PREFIX}/chat`,
} as const

export interface ApiErrorOptions {
  message: string
  status?: number | null
  code?: string
  details?: Record<string, unknown>
  requestId?: string
  retryable?: boolean
  isNetwork?: boolean
  isTimeout?: boolean
  isAborted?: boolean
}

export class ApiError extends Error {
  readonly status: number | null
  readonly code: string
  readonly details?: Record<string, unknown>
  readonly requestId?: string
  readonly retryable: boolean
  readonly isNetwork: boolean
  readonly isTimeout: boolean
  readonly isAborted: boolean

  constructor(options: ApiErrorOptions) {
    super(options.message)
    this.name = "ApiError"
    this.status = options.status ?? null
    this.code = options.code ?? "unknown_error"
    this.details = options.details
    this.requestId = options.requestId
    this.retryable = options.retryable ?? false
    this.isNetwork = options.isNetwork ?? false
    this.isTimeout = options.isTimeout ?? false
    this.isAborted = options.isAborted ?? false
  }
}

export function isAbortError(error: unknown): boolean {
  if (error instanceof ApiError) return error.isAborted
  return error instanceof DOMException && error.name === "AbortError"
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (error instanceof Error) {
    return new ApiError({ message: error.message || "Unexpected request failure.", code: "client_error" })
  }
  return new ApiError({ message: "Unexpected request failure.", code: "client_error" })
}

interface ErrorEnvelope {
  error?: {
    code?: unknown
    message?: unknown
    request_id?: unknown
    details?: unknown
  }
}

function parseJson(text: string): unknown {
  if (!text) return undefined
  try {
    return JSON.parse(text) as unknown
  } catch {
    return undefined
  }
}

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined
}

function errorFromResponse(
  status: number,
  text: string,
  headerRequestId: string | null,
): ApiError {
  const parsed = parseJson(text) as ErrorEnvelope | undefined
  const envelope = asRecord(parsed?.error)
  const message =
    typeof envelope?.message === "string" && envelope.message.trim()
      ? envelope.message
      : status === 0
        ? "The backend did not respond."
        : `Request failed with status ${status}.`
  const code = typeof envelope?.code === "string" ? envelope.code : `http_${status}`
  const requestId =
    typeof envelope?.request_id === "string"
      ? envelope.request_id
      : (headerRequestId ?? undefined)
  const details = asRecord(envelope?.details)
  const retryable = status === 408 || status === 429 || status >= 500
  return new ApiError({ message, status, code, details, requestId, retryable })
}

export function buildApiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`
}

export interface ApiRequestOptions {
  method?: "GET" | "POST" | "DELETE"
  body?: unknown
  signal?: AbortSignal
  timeoutMs?: number
  headers?: Record<string, string>
}

export interface RawResponse {
  status: number
  ok: boolean
  text: string
  requestId: string | null
}

/** Low-level JSON request used by typed service modules only. */
export async function apiFetch<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { method = "GET", body, signal, timeoutMs = 30_000, headers = {} } = options
  const controller = new AbortController()
  let timedOut = false
  const timer = globalThis.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const forwardAbort = () => controller.abort()
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener("abort", forwardAbort, { once: true })
  }

  try {
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData
    const requestHeaders: Record<string, string> = {
      Accept: "application/json",
      "X-Request-ID": createId("req"),
      ...headers,
    }
    let requestBody: BodyInit | undefined
    if (body !== undefined) {
      if (isFormData) {
        requestBody = body
      } else {
        requestHeaders["Content-Type"] = "application/json"
        requestBody = JSON.stringify(body)
      }
    }

    const response = await fetch(buildApiUrl(path), {
      method,
      headers: requestHeaders,
      body: requestBody,
      signal: controller.signal,
    })
    const text = await response.text()
    if (!response.ok) {
      throw errorFromResponse(response.status, text, response.headers.get("X-Request-ID"))
    }
    const parsed = parseJson(text)
    return parsed as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (timedOut) {
      throw new ApiError({
        message: `The request timed out after ${Math.round(timeoutMs / 1000)} seconds.`,
        code: "timeout",
        isTimeout: true,
        retryable: true,
      })
    }
    if (signal?.aborted || controller.signal.aborted) {
      throw new ApiError({ message: "The request was cancelled.", code: "aborted", isAborted: true })
    }
    throw new ApiError({
      message: `Cannot reach the Pocket-RAG backend at ${API_BASE_URL}. Make sure it is running and reachable.`,
      code: "network_error",
      isNetwork: true,
      retryable: true,
    })
  } finally {
    globalThis.clearTimeout(timer)
    signal?.removeEventListener("abort", forwardAbort)
  }
}

/**
 * Raw request that returns the body for non-2xx responses too. Used by the
 * readiness probe, which reports useful diagnostics with HTTP 503.
 */
export async function apiFetchRaw(path: string, timeoutMs = 8_000): Promise<RawResponse> {
  const controller = new AbortController()
  const timer = globalThis.setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(buildApiUrl(path), {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    })
    const text = await response.text()
    return {
      status: response.status,
      ok: response.ok,
      text,
      requestId: response.headers.get("X-Request-ID"),
    }
  } catch {
    throw new ApiError({
      message: `Cannot reach the Pocket-RAG backend at ${API_BASE_URL}.`,
      code: "network_error",
      isNetwork: true,
      retryable: true,
    })
  } finally {
    globalThis.clearTimeout(timer)
  }
}

export interface UploadOptions {
  onProgress?: (fraction: number) => void
  onUploadComplete?: () => void
  signal?: AbortSignal
  timeoutMs?: number
}

/** Multipart upload with real upload-progress events. */
export function uploadWithProgress<T>(
  path: string,
  formData: FormData,
  options: UploadOptions = {},
): Promise<T> {
  const { onProgress, onUploadComplete, signal, timeoutMs = 300_000 } = options
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    let settled = false

    const finish = () => {
      signal?.removeEventListener("abort", handleAbort)
    }
    const resolveOnce = (value: T) => {
      if (settled) return
      settled = true
      finish()
      resolve(value)
    }
    const rejectOnce = (error: ApiError) => {
      if (settled) return
      settled = true
      finish()
      reject(error)
    }
    const handleAbort = () => xhr.abort()

    xhr.open("POST", buildApiUrl(path))
    xhr.timeout = timeoutMs
    xhr.setRequestHeader("Accept", "application/json")
    xhr.setRequestHeader("X-Request-ID", createId("req"))

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress?.(Math.min(1, event.loaded / event.total))
      }
    }
    xhr.upload.onload = () => {
      onProgress?.(1)
      onUploadComplete?.()
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        const parsed = parseJson(xhr.responseText)
        resolveOnce(parsed as T)
        return
      }
      rejectOnce(errorFromResponse(xhr.status, xhr.responseText, xhr.getResponseHeader("X-Request-ID")))
    }
    xhr.onerror = () => {
      rejectOnce(
        new ApiError({
          message: `Cannot reach the Pocket-RAG backend at ${API_BASE_URL}. Make sure it is running and reachable.`,
          code: "network_error",
          isNetwork: true,
          retryable: true,
        }),
      )
    }
    xhr.ontimeout = () => {
      rejectOnce(
        new ApiError({
          message: `The upload timed out after ${Math.round(timeoutMs / 1000)} seconds.`,
          code: "timeout",
          isTimeout: true,
          retryable: true,
        }),
      )
    }
    xhr.onabort = () => {
      rejectOnce(new ApiError({ message: "The upload was cancelled.", code: "aborted", isAborted: true }))
    }

    if (signal) {
      if (signal.aborted) {
        rejectOnce(new ApiError({ message: "The upload was cancelled.", code: "aborted", isAborted: true }))
        return
      }
      signal.addEventListener("abort", handleAbort, { once: true })
    }

    xhr.send(formData)
  })
}
