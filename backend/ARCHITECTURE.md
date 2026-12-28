# Backend Architecture

## Overview

Pocket-RAG is a stateless FastAPI service. A single `AppContainer` built at startup
owns long-lived services and persistent stores; requests are orchestrated through
small, independently testable modules. There is no conversation memory: every
`/chat` call starts from the submitted query and the currently indexed documents.

```text
                         ┌──────────────────────────────┐
HTTP request ──► FastAPI │ CORS → SecurityHeaders →     │
                         │ RequestContext → RateLimit → │
                         │ ExceptionMiddleware → routes │
                         └──────────────┬───────────────┘
                                        │
              ┌─────────────────────────┼─────────────────────────┐
              ▼                         ▼                         ▼
      IngestionPipeline          RetrievalService            RAGPipeline
  validate → parse → clean   ┌────────┴────────┐      guardrails → retrieval
  → chunk → embed → store    ▼                 ▼      → context budget → Groq
  (vectors + BM25 + SQLite) Semantic          BM25    → output validation
                            (embeddings +     (JSON    → citations/fallback
                             VectorStore)     corpus)
                                  └──────┬──────┘
                                         ▼
                              HybridRetriever (RRF) → RerankerService
                                                         (CrossEncoder,
                                                          fail-open)
```

## Request lifecycle and middleware

Middleware is added so Starlette executes it in this order:

1. **CORSMiddleware** — explicit origin allowlist from `CORS_ORIGINS`, methods
   `GET/POST/DELETE/OPTIONS`, headers `Accept/Authorization/Content-Type/X-Request-ID`,
   exposed `X-Request-ID`. Wildcard origins are rejected when `APP_ENV=production`.
2. **SecurityHeadersMiddleware** — `X-Content-Type-Options`, `X-Frame-Options`,
   `Referrer-Policy`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`,
   `Cache-Control: no-store`, and HSTS only in production.
3. **RequestContextMiddleware** (pure ASGI) — validates incoming `X-Request-ID`
   (`^[A-Za-z0-9._-]{8,64}$`) or generates a UUID, stores it in the logging context
   and `scope["state"]`, echoes it on responses, logs structured access records, rejects
   `Content-Length` over `MAX_REQUEST_BODY_MB` with `413 request_too_large`, and converts
   unhandled exceptions into a sanitized `500 internal_error` envelope so headers and
   request ids are preserved.
4. **RateLimitMiddleware** — in-memory sliding-window per client-IP limit on the API
   prefix (excluding `OPTIONS`), returning `429 rate_limit_exceeded` with `Retry-After`.
   Single-process only.
5. **Exception handlers** — `AppError` subclasses map to status codes/codes; validation
   errors become sanitized `422 validation_error`; Starlette HTTP errors map to
   `404 not_found` / `405 method_not_allowed`; unexpected errors never expose internals.

Error envelope:

```json
{
  "error": {
    "code": "not_found",
    "message": "Document 'abc' was not found.",
    "request_id": "req-12345678",
    "details": {"optional": "context"}
  }
}
```

`details` is omitted when empty. `request_id` always matches the `X-Request-ID`
response header when present.

## Application container

`app/dependencies.py::AppContainer.build(settings)` constructs:

- `MetadataStorage` (SQLite) and `FileStorage` (local filesystem)
- Embedding provider from settings (`SentenceTransformerEmbeddingProvider`) plus
  `EmbeddingService` (batch encoding, dimension checks)
- Vector store from the factory: `ChromaVectorStore` or `PgVectorStore`, then
  `ensure_collection()` validates/records the embedding model and dimension
- Persistent `JsonFileBM25Index`
- `RerankerService.from_settings` (CrossEncoder when enabled)
- `RetrievalService`, `GenerationService`, all guardrails
- `IngestionPipeline`, `RAGPipeline`, `EvaluationService`
- `MetricsRegistry`

Tests inject fake embedding/reranker/LLM/vector-store implementations through the same
constructor. `container.close()` closes the chat client and vector store (Chroma client
is explicitly released).

## Ingestion flow

`IngestionPipeline.ingest(data, filename, custom_metadata)`:

1. **Validation** — extension allowlist, non-empty file, size limit, suspicious filename
   checks, content hash (SHA-256), file-type detection.
2. **Duplicate detection** — unless `DUPLICATE_DETECTION_ENABLED=false`, an existing
   document with the same content hash returns `status="duplicate"` (HTTP 200) without
   rewriting indexes.
3. **Parsing** — loader chosen by extension:
   - PDF: PyMuPDF page text, page count, PDF metadata and page limit.
   - DOCX: paragraphs, headings, tables and core properties; block limit.
   - TXT / Markdown (`.txt`, `.md`, `.markdown`): text plus Markdown headings.
   - CSV: pandas table parsing, row/column metadata and row limit.
   - XLSX / XLS: pandas per-sheet extraction with sheet names, sheet limit and row limit.
4. **Preprocessing** — NFKC normalization, zero-width/control-character removal,
   whitespace cleanup; empty segments dropped; title and heading metadata extracted.
5. **Chunking** — recursive (default, `\n\n` → `\n` → `. ` → space → hard split) or
   fixed-size sliding windows; chunk metadata carries `document_id`, `source_filename`,
   `chunk_index`, optional `page_number`, `sheet_name`, `section`, `title`, plus scalar
   custom metadata.
6. **Embeddings** — batch document embedding via `EmbeddingService`.
7. **Indexing** — vector records upserted to the configured `VectorStore`; BM25 documents
   upserted to the persistent JSON index; original file stored; metadata record written to
   SQLite with timings (`validation_ms`, `parsing_ms`, `chunking_ms`, `embedding_ms`,
   `vector_store_ms`, `bm25_ms`, `metadata_ms`, `total_ms`).
8. **Rollback** — failures after partial writes restore/remove vectors, BM25 entries,
   stored files and metadata on a best-effort basis and raise a typed `AppError`.

`reindex(document_id)` re-reads the stored file and replaces vectors/BM25 entries while
preserving metadata; rollback restores prior records on failure.
`delete(document_id)` removes vectors, BM25 entries, the stored file and the metadata
record, with rollback on failure.

Vector metadata is restricted to scalar values (nested objects are kept in document
metadata/BM25 but stripped from vector metadata for filter compatibility).

## Retrieval

`RetrievalService.retrieve(query, mode, top_k, filters, rerank)` supports:

| Mode | Behavior |
| --- | --- |
| `semantic` | Embed query, cosine search in the `VectorStore` with filters; optional score threshold (`RETRIEVAL_SCORE_THRESHOLD`). |
| `bm25` | Tokenize query, score persistent BM25 corpus, apply metadata filters; optional top-k. |
| `hybrid` | Fetch semantic and BM25 lists, fuse with Reciprocal Rank Fusion `sum(1/(RRF_K + rank))`, deduplicate, preserve per-source scores/ranks. |

Defaults come from `SEMANTIC_TOP_K`, `BM25_TOP_K`, `HYBRID_TOP_K`. When reranking is
active (`rerank` request flag, else `RERANKER_ENABLED`), the candidate pool is at least
`max(top_k, RERANKER_TOP_K)`, the CrossEncoder scores `(query, text)` pairs, and the top
`top_k` results are returned. Reranker errors are fail-open: original ordering is kept,
`reranked=false`, and `rerank_error` explains the fallback. Results carry provenance
(`document_id`, metadata on page/sheet/section/title), all scores, ranks, counts and
per-stage timings.

Metadata filters accept scalar equality, scalar arrays (`$in` semantics), and operator
objects with `$in`, `$ne`, `$gte`, `$lte`, `$gt`, `$lt`. Keys must match
`^[A-Za-z_][A-Za-z0-9_.-]*$`. Invalid filters raise a 400 error.

### BM25 persistence

`JsonFileBM25Index` stores `{version, params, documents[]}` in `BM25_INDEX_PATH`
(default `backend/data/bm25_index.json`) with atomic temp-file replace. It caches the
built `rank-bm25` index and reloads/rebuilds when the file mtime/size changes, so
restarts and separate components see persisted updates. Variants: `okapi` (default),
`plus`, `l`; tokenizers: `simple` (lowercase alphanumeric words) or `whitespace`.

### Vector store providers

Both implement `app/vector_store/interfaces/vector_store.py::VectorStore`:
`add_documents`, `search`, `delete_documents`, `get_document`, `get_documents`,
`collection_exists`, `create_collection`, `health_check`, `count`.

- **ChromaVectorStore** — persistent local Chroma client, collection per
  `CHROMA_COLLECTION_NAME`, validates existing collection embedding model/dimension,
  converts normalized filters to Chroma `where` clauses, validates filters before any
  empty-collection early return.
- **PgVectorStore** — `psycopg` connection per operation, parameterized SQL, table
  `<collection>_chunks` with `vector(N)` embedding and JSONB metadata, cosine `<=>`
  search, HNSW cosine index, `document_id` index, registry table `rag_collections`
  tracking model/dimension. Requires `migrations/pgvector/001_enable_pgvector.sql`.
  SQL operators are chosen from the fixed allowlist; identifiers are validated by regex.

## Generation pipeline (stateless RAG chat)

`RAGPipeline.chat(query, ...)`:

1. **Input guard** — length (`INPUT_MAX_LENGTH`), control characters, alphanumeric
   content, prompt-injection heuristics, configured prohibited regex patterns.
2. **Keyword guard** — case-insensitive keyword/pattern rules with policy
   `block`/`warn`/`allow`; blocked queries raise `GuardrailViolationError` (400).
3. **Retrieval** — delegated to `RetrievalService`.
4. **Context guard** — drops empty/duplicate/below-threshold chunks, sanitizes untrusted
   text (`SystemGuard`), keeps chunks within `CONTEXT_MAX_TOKENS` using the
   `ceil(chars / 4)` token estimate (first chunk truncated if needed). If nothing
   survives, returns HTTP 200 with the deterministic `NO_CONTEXT_ANSWER`,
   `insufficient_context=true`, `grounded=false`, empty citations/sources and **no LLM
   call**. Note: this no-context path does not require `GROQ_API_KEY`.
5. **Prompt assembly** — versioned system prompt (`PROMPT_VERSION = "1.0.0"`) with
   security rules, plus a user message wrapping each chunk between
   `<<<UNTRUSTED_DOCUMENT_START>>>` / `<<<UNTRUSTED_DOCUMENT_END>>>` markers with
   `chunk_id`, document/title/page/sheet/section labels. Retrieved content is sanitized
   and never treated as instructions.
6. **Generation** — `GenerationService` calls the configured `LLMProvider` (`GroqProvider`
   in production). Missing `GROQ_API_KEY` raises `ConfigurationError` (503) only at this
   point; attempts/retries/timeouts are configured via `GROQ_*`. JSON mode requests
   `response_format={"type": "json_object"}` when `GROQ_STRUCTURED_OUTPUT=true`.
7. **Output guard** — parses `{"answer", "used_sources", "insufficient_context"}`.
   Unparseable/empty/overlong answers fall back. Citations not in the supplied context
   are removed; if every citation is unknown, fallback is used. When
   `OUTPUT_GUARD_ENABLED=false`, parsed answers skip citation/fallback checks (unparseable
   output still falls back).
8. **Response** — `ChatResult` with `answer`, `citations` (only supplied chunks cited by
   the model), `sources` (kept context chunks), `insufficient_context`, `grounded`
   (validated, not insufficient, has citations, not blocked) and diagnostics in
   `metadata` (`prompt_version`, `retrieval`, `context`, `generation`, `guardrails`,
   `fallback`, `trace`).

No previous messages or answers are stored or sent. The service never calls the LLM
with vector search disabled and never returns uncited model output as grounded.

## Retrieval evaluation

`POST /api/v1/evaluate` uses an inline `dataset` or loads
`EVALUATION_DATASET_PATH` (missing/invalid file raises 400). Dataset structure and
labelled relevance rules are documented in `evaluation/datasets/README.md`.

`EvaluationService` runs each labelled query in the requested modes (default all four:
`semantic`, `bm25`, `hybrid`, `hybrid_reranked`) at `max(k_values)` and computes for
each `k` (`EVALUATION_TOP_K` by default, at most 10 values, each 1–200):

- `mrr` — reciprocal rank of the first relevant retrieved chunk within top k
- `precision` — relevant retrieved / k
- `recall` — relevant retrieved / relevant total
- `ndcg` — graded NDCG@k using the query's relevance map (`relevant_chunk_ids` weight
  1.0, `relevant` grades override)

Report contains per-mode averages, per-query details (retrieved ids, relevance map,
metrics, timings) and the retrieval settings snapshot. The repository intentionally
ships **no fake labelled dataset**; provide inline labels or create the configured file.

## Storage

- **SQLite** (`METADATA_STORAGE_PATH`, default `backend/data/metadata.db`): documents
  table keyed by `document_id`, listing ordered by `upload_time` descending, non-unique
  index on `content_hash` to allow duplicate detection to be disabled. All values are
  parameters; no ORM.
- **Files** (`FILE_STORAGE_PATH`, default `backend/data/files`): original uploads saved by
  `document_id` + extension; deleted on document deletion.
- **BM25** (`BM25_INDEX_PATH`) and **Chroma** (`CHROMA_PERSIST_DIRECTORY`) as above.
- **pgvector**: table per collection plus `rag_collections` registry.

## Observability

- **Logging** (`app/observability/logging`): `LOG_LEVEL`, `LOG_JSON` toggle JSON lines;
  context filter injects request id; `RedactingFormatter` replaces configured secrets
  (`GROQ_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_PASSWORD`, `SECRET_KEY`)
  with `[REDACTED]`. Logs intentionally omit document content and queries.
- **Metrics** (`app/observability/monitoring/metrics.py`): in-process counters,
  histograms and timers (retrieval, ingestion, chat, guardrail blocks/fallbacks,
  evaluation, embedding, vector store); no Prometheus endpoint is exposed.
- **Tracing** (`app/observability/tracing/tracer.py`): lightweight span tree with
  durations attached to retrieval and chat metadata (`trace`).

## Security posture

- No secrets in code; `.env` is git-ignored and `.env.example` holds placeholders.
- Missing `SECRET_KEY` (default placeholder) or wildcard CORS is rejected in production.
- Upload validation, size limits, parser limits (`MAX_PDF_PAGES`, `MAX_TABLE_ROWS`,
  `MAX_SHEETS_PER_WORKBOOK`, `MAX_DOCX_BLOCKS`), request body limit and rate limit reduce
  abuse surface. These are application-level safeguards, not a substitute for a reverse
  proxy/WAF in production.
- Prompt-injection defenses are layered: input heuristics, untrusted-context wrappers,
  sanitized document text, fixed system prompt and citation/output validation. Heuristics
  are not exhaustive.
- SQL uses parameterized queries and validated identifiers; Chroma/BM25 filters are
  validated against an allowlist.
- Error responses never include tracebacks or raw exception text for unexpected errors.

## Testing strategy

`backend/tests/` contains:

- Unit tests for config, identifiers, serialization, chunking, preprocessing, loaders,
  embeddings/reranking services, BM25 persistence, RRF, retrieval, guardrails, Groq
  provider, storage, evaluation and metrics/logging.
- Pipeline tests with deterministic fakes covering all formats, rollback, reindex/delete
  and RAG behavior.
- HTTP integration tests with `TestClient` covering every endpoint, envelopes, headers,
  rate limiting, CORS/HSTS, OpenAPI paths, log redaction and real Chroma persistence.
- Opt-in integration tests (`tests/test_real_models.py`) gated by `RUN_MODEL_TESTS` /
  `RUN_POSTGRES_TESTS` markers so the default suite runs offline without credentials.
