# API Reference

Base URL: `http://localhost:8000`

- All request/response bodies are JSON except multipart uploads.
- API routes are prefixed with `API_V1_PREFIX` (default `/api/v1`).
- Swagger UI: `/docs`; ReDoc: `/redoc`; OpenAPI schema: `/openapi.json`.
- The service is stateless: no session, authentication or conversation history is stored.
  Deploy behind your own auth/rate-limiting gateway for multi-user production use.

## Common behavior

### Error envelope

Every handled error returns:

```json
{
  "error": {
    "code": "not_found",
    "message": "Document 'abc' was not found.",
    "request_id": "4f1c2a77-7e0a-4b4e-9f3a-1d5b6c7d8e9f",
    "details": {}
  }
}
```

`details` is omitted when empty. Unexpected errors return HTTP 500 with
`{"error":{"code":"internal_error","message":"An unexpected error occurred.","request_id":"..."}}`
and never include stack traces or internal exception text.

### Request ID

Send `X-Request-ID` matching `^[A-Za-z0-9._-]{8,64}$` to correlate logs; invalid or
missing values are replaced with a generated UUID. The effective id is returned in the
`X-Request-ID` response header and in error envelopes.

### Headers

Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`,
`Permissions-Policy`, `Cache-Control: no-store`, `X-Request-ID`, and
`Strict-Transport-Security` only when `APP_ENV=production`. CORS allows configured
`CORS_ORIGINS` only.

### Limits

- Request body > `MAX_REQUEST_BODY_MB` → `413 request_too_large`.
- Uploads > `MAX_UPLOAD_SIZE_MB` → `413 file_too_large`.
- API routes limited to `RATE_LIMIT_PER_MINUTE` requests per client IP per 60s (in-memory,
  single process); exceeded → `429 rate_limit_exceeded` with `Retry-After`. Set `0` to disable.

### Error codes

| HTTP | Code | Meaning |
| --- | --- | --- |
| 400 | `invalid_file`, `empty_file` | Upload validation failed |
| 400 | `guardrail_blocked` | Input/keyword guard blocked the query (`details.guardrail`, `details.reason`) |
| 400 | `evaluation_failed` | Invalid/missing evaluation dataset or parameters |
| 400 | `invalid_query`, `invalid_retrieval_mode`, `invalid_top_k` | Invalid retrieval invocation |
| 400 | `embedding_dimension_mismatch` | Embedding dimension disagrees with configured/stored dimension |
| 404 | `not_found` | Route or document not found |
| 405 | `method_not_allowed` | HTTP method not supported by route |
| 413 | `file_too_large`, `request_too_large` | Size limits exceeded |
| 415 | `unsupported_file_type` | Extension not in `ALLOWED_EXTENSIONS` or MIME/content mismatch |
| 422 | `validation_error`, `parse_error`, `resource_limit_exceeded` | Invalid request body/form or document parse/limit failure |
| 429 | `generation_rate_limited`, `rate_limit_exceeded` | Groq rate limit or local request rate limit |
| 500 | `ingestion_failed`, `internal_error` | Unexpected server failure (sanitized) |
| 502 | `generation_failed` | Groq request failed |
| 503 | `configuration_error`, `embedding_failed`, `vector_store_error`, `vector_store_connection_error`, `bm25_index_error`, `retrieval_failed`, `generation_auth_failed` | Missing configuration or dependency outage |

Validation errors (`422`) return `details.errors` as a list of `{loc, msg, type}` with
stack traces removed.

## Health

### `GET /health`

Liveness. Always 200 while the process is serving.

```json
{"status": "ok", "service": "Pocket-RAG", "version": "0.1.0"}
```

### `GET /health/ready`

Checks SQLite metadata storage, BM25 index, vector store (connection + collection) and
reports embedding configuration and whether the LLM is configured (optional). Returns
`200` with `status="ready"` when all required checks pass, otherwise `503` with
`status="not_ready"`. Missing Groq key sets `llm.ok=false` and `degraded=true` but does
not make the service unready.

```json
{
  "status": "ready",
  "service": "Pocket-RAG",
  "version": "0.1.0",
  "degraded": true,
  "checks": {
    "vector_store": {
      "ok": true,
      "required": true,
      "details": {
        "provider": "chroma",
        "collection": "pocket_rag",
        "healthy": true,
        "collection_initialized": true,
        "record_count": 12
      }
    },
    "metadata_storage": {"ok": true, "required": true, "details": {"backend": "sqlite"}},
    "bm25_index": {"ok": true, "required": true, "details": {"backend": "json"}},
    "embeddings": {
      "ok": true,
      "required": true,
      "details": {
        "provider": "sentence_transformers",
        "model": "sentence-transformers/all-MiniLM-L6-v2",
        "dimension": 384,
        "loaded": false
      }
    },
    "llm": {
      "ok": false,
      "required": false,
      "details": {"provider": "groq", "model": "openai/gpt-oss-20b", "configured": false}
    }
  }
}
```

## Ingestion

### `POST /api/v1/ingest`

Multipart form fields:

| Field | Required | Description |
| --- | --- | --- |
| `file` | yes | Document. Extensions: `.pdf`, `.docx`, `.txt`, `.md`, `.markdown`, `.csv`, `.xlsx`, `.xls` (configurable via `ALLOWED_EXTENSIONS`). |
| `metadata` | no | JSON object string of custom metadata, applied to the document and scalar values copied to vector chunk metadata. |

```bash
curl -X POST http://localhost:8000/api/v1/ingest \
  -F "file=@handbook.pdf" \
  -F 'metadata={"category":"hr","author":"People Team"}'
```

- `201 Created`: document ingested and indexed.
- `200 OK`: identical content (same SHA-256 hash) already exists when
  `DUPLICATE_DETECTION_ENABLED=true`; response has `status="duplicate"`.
- Duplicate content while detection is disabled inserts a second document.

Response (`IngestionResult`):

```json
{
  "status": "ingested",
  "document": {
    "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
    "filename": "handbook.pdf",
    "file_type": "pdf",
    "extension": ".pdf",
    "content_hash": "8d0c...64-hex-chars...",
    "size_bytes": 48213,
    "upload_time": "2026-01-15T10:00:00.000000+00:00",
    "updated_at": "2026-01-15T10:00:00.000000+00:00",
    "page_count": 12,
    "sheet_names": [],
    "chunk_count": 18,
    "status": "indexed",
    "metadata": {
      "filename": "handbook.pdf",
      "file_type": "pdf",
      "title": "Employee Handbook",
      "category": "hr",
      "author": "People Team"
    }
  },
  "chunk_count": 18,
  "timings_ms": {
    "validation_ms": 0.4,
    "parsing_ms": 12.1,
    "chunking_ms": 1.2,
    "embedding_ms": 340.5,
    "vector_store_ms": 8.9,
    "bm25_ms": 2.2,
    "metadata_ms": 1.1,
    "total_ms": 366.4
  }
}
```

`document.metadata` always includes `filename`, `file_type` and document-derived fields
(`title`, `page_count`, `sheet_names`, `headings`, `columns` where applicable); custom
metadata is merged without overwriting reserved keys. Ingestion is transactional with
best-effort rollback across vector store, BM25, files and SQLite on failure.

### `POST /api/v1/ingest/batch`

Multipart fields: `files` (one or more, max 20), optional `metadata` JSON object applied
to every file. Files are processed sequentially; per-file failures appear as
`status="failed"` items and do not abort the batch. `>20` files returns 400
`validation_error` with `details.max_files=20`.

```bash
curl -X POST http://localhost:8000/api/v1/ingest/batch \
  -F "files=@handbook.pdf" -F "files=@policy.md"
```

Response:

```json
{
  "total": 2,
  "ingested": 1,
  "duplicates": 0,
  "failed": 1,
  "items": [
    {
      "filename": "handbook.pdf",
      "status": "ingested",
      "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
      "chunk_count": 18,
      "timings_ms": {"total_ms": 366.4}
    },
    {
      "filename": "broken.txt",
      "status": "failed",
      "document_id": null,
      "chunk_count": null,
      "timings_ms": {},
      "error": {"code": "parse_error", "message": "Document contains no extractable text after preprocessing."}
    }
  ]
}
```

## Documents

### `GET /api/v1/documents`

Query parameters: `limit` (1–200, default 50), `offset` (>=0, default 0). Returns
documents newest first.

```json
{
  "items": [{"document_id": "23ea...", "filename": "handbook.pdf", "...": "..."}],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

### `GET /api/v1/documents/{document_id}`

Returns a `DocumentRecord` or `404 not_found`.

### `DELETE /api/v1/documents/{document_id}`

Deletes vectors, BM25 entries, the stored original file and metadata. Returns 404 when
the document does not exist.

```json
{
  "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
  "deleted_vectors": 18,
  "deleted_bm25_entries": 18,
  "file_deleted": true
}
```

### `POST /api/v1/documents/{document_id}/reindex`

Re-parses the stored original file, re-chunks, re-embeds and replaces its vectors and
BM25 entries while preserving the document id, metadata and content hash. Returns 404
when missing; rollback restores previous indexes on failure.

```json
{
  "status": "reindexed",
  "document": {"document_id": "23ea...", "filename": "handbook.pdf", "...": "..."},
  "chunk_count": 18,
  "timings_ms": {"total_ms": 371.2}
}
```

## Retrieval

### `POST /api/v1/retrieve`

Request body (`extra` fields forbidden):

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `query` | string, 1–100000 chars | required | Search query |
| `mode` | `hybrid` \| `semantic` \| `bm25` | `hybrid` | Retrieval strategy |
| `top_k` | int 1–200 | mode's configured top_k | Number of final results |
| `filters` | object | none | Metadata filter (see below) |
| `rerank` | bool | `RERANKER_ENABLED` | Force reranking on/off for this request (when reranker enabled) |

```bash
curl -X POST http://localhost:8000/api/v1/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"How many annual leave days?","mode":"hybrid","top_k":5,"filters":{"category":"hr"},"rerank":true}'
```

Response (`RetrievalOutcome`):

```json
{
  "query": "How many annual leave days?",
  "mode": "hybrid",
  "results": [
    {
      "chunk_id": "23ea...piece0002",
      "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
      "text": "Employees receive twenty days of paid annual leave...",
      "metadata": {
        "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
        "chunk_index": 2,
        "source_filename": "handbook.pdf",
        "category": "hr",
        "page_number": 4
      },
      "score": 0.0325,
      "source": "hybrid",
      "semantic_score": 0.71,
      "bm25_score": 4.2,
      "rrf_score": 0.0325,
      "rerank_score": 6.31,
      "ranks": {"semantic": 2, "bm25": 1, "rrf": 1},
      "scores": {"semantic": 0.71, "bm25": 4.2, "rrf": 0.0325}
    }
  ],
  "reranked": true,
  "rerank_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
  "rerank_error": null,
  "counts": {"semantic": 10, "bm25": 10, "fused": 14, "final": 5},
  "timings_ms": {"semantic_ms": 4.1, "bm25_ms": 0.3, "fusion_ms": 0.1, "rerank_ms": 45.0, "total_ms": 49.6}
}
```

- `mode="semantic"`: `source="semantic"`; `mode="bm25"`: `source="bm25"`.
- Reranker failure is fail-open: `reranked=false`, `rerank_error` populated, original
  fused/retrieval ordering returned.
- `RETRIEVAL_SCORE_THRESHOLD` filters semantic results below the threshold.
- Empty results are valid (`results: []`, counts show zero) if nothing matched.

### Metadata filters

```json
{
  "category": "hr",
  "tags": ["policy", "benefits"],
  "page_number": {"$gte": 2, "$lte": 10},
  "author": {"$ne": "unknown"},
  "category": {"$in": ["hr", "finance"]}
}
```

- Keys must match `^[A-Za-z_][A-Za-z0-9_.-]*$`.
- Values: scalar equality, non-empty list of scalars (membership), or operator object
  using `$in`, `$ne`, `$gte`, `$lte`, `$gt`, `$lt` (`$in` requires non-empty scalar list;
  range operators require numbers).
- Invalid filters in API requests fail request validation with `422 validation_error`;
  invalid filters reaching a vector store directly raise `400 vector_store_error`.

## Chat (stateless RAG)

### `POST /api/v1/chat`

Request body (`extra` fields forbidden):

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `query` | string, 1–100000 chars | required | User question |
| `mode` | `hybrid` \| `semantic` \| `bm25` | `hybrid` | Retrieval mode |
| `top_k` | int 1–200 | mode's configured top_k | Final retrieval result count |
| `filters` | object | none | Metadata filter |
| `rerank` | bool | `RERANKER_ENABLED` | Force reranking for this request |
| `max_context_tokens` | int 1–100000 | `CONTEXT_MAX_TOKENS` | Prompt context budget |

No conversation history is accepted or stored; every call is independent.

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"query":"How many annual leave days do employees get?"}'
```

Intent routing (`IntentGuard`) runs after the input and keyword guards:

- Only two intent categories are permitted: `basic_conversation` (greetings,
  acknowledgements, thanks, small talk, farewells) and `document_query` (questions,
  summaries, explanations, extraction, comparison, analysis, structure/metadata about
  uploaded documents). Keyword matching remains a supplementary configurable layer and
  is not the sole classifier.
- `basic_conversation` turns go directly to the LLM with a dedicated restricted
  conversation system prompt and **no retrieval**. They return `200 OK` with
  `citations=[]`, `sources=[]`, `grounded=false`, `insufficient_context=false`, and
  `metadata.intent.category="basic_conversation"`; `metadata.retrieval` and
  `metadata.context` are `null`, and the output guard rejects document claims or
  citations from the model.
- `document_query` turns use the unchanged full RAG pipeline (hybrid retrieval, context
  budgeting, grounded prompt, citation/output validation). A leading or trailing
  greeting does not change this.
- Out-of-scope requests (general knowledge, coding/programming/debugging/tutorials,
  unrelated content creation, or requests explicitly unrelated to documents), mixed
  greeting + unrelated requests, and prompt-injection/override attempts are refused with
  `400 guardrail_blocked` using `details.guardrail` and `details.reason`
  (`out_of_scope_query` for out-of-scope intent, `prompt_injection_detected` for input
  guard injection matches). Mixed greeting + unrelated requests include a brief greeting
  in the refusal message. No retrieval or LLM call is made for blocked requests.

Behavior:

- Input/keyword/intent guard block → `400 guardrail_blocked` with `details.guardrail` and
  `details.reason`.
- Insufficient/missing relevant context → `200 OK` with deterministic no-context answer,
  `insufficient_context=true`, `grounded=false`, empty `citations`/`sources`, and no LLM
  call (so no `GROQ_API_KEY` needed for this path).
- Missing/invalid Groq key when generation is required → `503 configuration_error`.
- Groq failure after retries → `502 generation_failed`; Groq rate limit → `429
  generation_rate_limited`; auth rejection → `503 generation_auth_failed`.
- Output guard fallback → `200 OK` with deterministic fallback answer,
  `insufficient_context=true`, `grounded=false`, `metadata.fallback` set to the reason.

Response (`ChatResult`):

```json
{
  "answer": "Employees receive twenty days of paid annual leave.",
  "citations": [
    {
      "chunk_id": "23ea...piece0002",
      "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
      "filename": "handbook.pdf",
      "title": "Employee Handbook",
      "page_number": 4,
      "sheet_name": null,
      "section": null,
      "snippet": "Employees receive twenty days of paid annual leave..."
    }
  ],
  "sources": [
    {
      "chunk_id": "23ea...piece0002",
      "document_id": "23ea53cf1e9e4a7f8a2e52d3c2d2f0f4",
      "text": "Employees receive twenty days of paid annual leave...",
      "metadata": {"source_filename": "handbook.pdf", "page_number": 4},
      "score": 0.0325,
      "source": "hybrid",
      "semantic_score": 0.71,
      "bm25_score": 4.2,
      "rrf_score": 0.0325,
      "rerank_score": 6.31,
      "ranks": {"semantic": 2, "bm25": 1, "rrf": 1},
      "scores": {"semantic": 0.71, "bm25": 4.2, "rrf": 0.0325}
    }
  ],
  "insufficient_context": false,
  "grounded": true,
  "metadata": {
    "prompt_version": "1.0.0",
    "intent": {"category": "document_query", "signals": ["document_reference", "document_task"]},
    "retrieval": {"mode": "hybrid", "reranked": true, "rerank_model": "...", "rerank_error": null, "counts": {}, "timings_ms": {}},
    "context": {"kept_count": 1, "dropped_count": 0, "estimated_tokens": 42, "truncated": false, "sanitized_count": 0},
    "generation": {
      "provider": "groq",
      "model": "openai/gpt-oss-20b",
      "parsed": true,
      "parse_error": null,
      "usage": {"prompt_tokens": 512, "completion_tokens": 28, "total_tokens": 540},
      "latency_ms": 640.2,
      "attempts": 1,
      "finish_reason": "stop"
    },
    "guardrails": [{"guardrail": "input_guard", "action": "allow", "reason": "ok", "details": {}}],
    "fallback": null,
    "trace": {"name": "chat", "duration_ms": 695.1, "spans": []}
  }
}
```

`grounded=true` requires a validated non-fallback answer with `insufficient_context=false`
and at least one valid citation. Unknown citations returned by the model are removed and
not exposed in `citations`. `snippet` is a bounded excerpt (up to 300 chars) of chunk text.

## Evaluation

### `POST /api/v1/evaluate`

Request body (`extra` fields forbidden):

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `dataset` | object | load `EVALUATION_DATASET_PATH` | Inline dataset (same schema as the JSON file) |
| `k_values` | list[int] | `[EVALUATION_TOP_K]` | 1–10 unique-ish values, each 1–200 (sorted/deduped) |
| `modes` | list[str] | all four | Subset of `semantic`, `bm25`, `hybrid`, `hybrid_reranked` |

If `dataset` is omitted and the configured file does not exist or is invalid → `400
evaluation_failed`. Invalid query labels/parameters → `422 validation_error` (schema) or
`400 evaluation_failed`.

```bash
curl -X POST http://localhost:8000/api/v1/evaluate \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": {
      "name": "smoke",
      "queries": [
        {"query_id": "q1", "query": "annual leave days", "relevant_chunk_ids": ["chunk-a"]},
        {"query_id": "q2", "query": "travel expenses", "relevant": {"chunk-b": 2.0, "chunk-c": 1.0}}
      ]
    },
    "k_values": [1, 3, 5],
    "modes": ["bm25", "hybrid", "hybrid_reranked"]
  }'
```

Response (`EvaluationReport`):

```json
{
  "dataset_name": "smoke",
  "k_values": [1, 3, 5],
  "modes": {
    "bm25": {
      "mode": "bm25",
      "reranked": false,
      "query_count": 2,
      "metrics": {
        "1": {"mrr": 0.5, "precision": 0.5, "recall": 0.25, "ndcg": 0.5},
        "3": {"mrr": 0.5, "precision": 0.25, "recall": 0.5, "ndcg": 0.55},
        "5": {"mrr": 0.5, "precision": 0.2, "recall": 0.75, "ndcg": 0.72}
      },
      "queries": [
        {
          "query_id": "q1",
          "query": "annual leave days",
          "relevant_count": 1,
          "relevance": {"chunk-a": 1.0},
          "retrieved_ids": ["chunk-a", "chunk-x", "chunk-y"],
          "metrics": {
            "1": {"mrr": 1.0, "precision": 1.0, "recall": 1.0, "ndcg": 1.0},
            "3": {"mrr": 1.0, "precision": 0.333333, "recall": 1.0, "ndcg": 1.0},
            "5": {"mrr": 1.0, "precision": 0.2, "recall": 1.0, "ndcg": 1.0}
          },
          "reranked": false,
          "timings_ms": {"retrieval_ms": 0.4, "total_ms": 0.6}
        }
      ]
    }
  },
  "generated_at": "2026-01-15T10:05:00.000000+00:00",
  "settings": {
    "retrieval_score_threshold": 0.0,
    "rrf_k": 60,
    "reranker_enabled": true,
    "reranker_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
    "semantic_top_k": 10,
    "bm25_top_k": 10,
    "hybrid_top_k": 10,
    "evaluation_top_k": 5
  }
}
```

Metric definitions per query and `k`: `mrr` = reciprocal rank of first relevant chunk in
top k (0 if none); `precision` = relevant retrieved in top k / k; `recall` = relevant
retrieved in top k / total relevant; `ndcg` = graded DCG@k (`(2^grade - 1) / log2(rank + 1)`)
divided by ideal DCG@k over the query's relevance map. Mode metrics average each metric
across queries.

## Session, history and streaming contract (not implemented)

The current backend is stateless and exposes no session, conversation-history or streaming
endpoints. `GET /api/v1/config` reports this explicitly:

```json
{
  "streaming_supported": false,
  "session_history_supported": false,
  "workspace_scoping_supported": true
}
```

The current frontend therefore:

- Stores conversations (titles, messages, timestamps) in browser `localStorage` under
  `pocket-rag:sessions:v1` and the active session id under `pocket-rag:active-session:v1`.
- Uses each conversation's local session id as its `workspace_id`: uploads attach it as
  `metadata.workspace_id` and document listing / chat requests filter on it.
- Sends every `POST /api/v1/chat` request independently; no conversation history is sent
  or persisted by the backend.
- Reads one complete JSON `ChatResult` per chat request (no SSE/WebSocket streaming).

If server-side sessions and streaming are added, the expected contract is:

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/sessions` | Create a session; returns `{ session_id, created_at }` |
| `GET /api/v1/sessions/{session_id}` | Session metadata and messages |
| `GET /api/v1/sessions/{session_id}/messages` | Message history for the session |
| `DELETE /api/v1/sessions/{session_id}` | Delete the session, its messages and workspace documents |
| `POST /api/v1/chat` (extended) | Accept optional `session_id`; apply conversation history and workspace scoping server-side |
| Streaming chat (for example `POST /api/v1/chat/stream`) | Incremental answer events with the same final citations and sources; `streaming_supported` becomes `true` |

None of these endpoints exist in the current backend; do not assume they return data.
