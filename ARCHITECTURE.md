# Architecture.md - System Architecture

## High-Level Architecture

```mermaid
flowchart TD
    subgraph Frontend [frontend/ (React + Vite + TypeScript + Tailwind + shadcn/ui)]
        direction LR
        AppShell[App.tsx - Page shell (skip link + main landmark)]
        Hero[prisma-hero.tsx - Landing hero + word animations]
        ChatUI[ChatPage, ChatInput, ChatMessage, SourceReferences]
        DocUI[KnowledgePage, DocumentCard, DocumentDetailsDialog, SettingsPage]
        UIPrimitives[shadcn/ui components: composer, panels, dialogs, toasts]
    end

    subgraph Backend [backend/ (FastAPI service)]
        direction TB
        Container[AppContainer - built at lifespan; injected via Depends[get_container]]
        CORS[CORSMiddleware - explicit origin allowlist]
        SecHeaders[SecurityHeadersMiddleware - security headers]
        RCM[RequestContextMiddleware - X-Request-ID, body limit, exception sanitization]
        RateLimiter[RateLimitMiddleware - per-IP sliding window]
        Routes[REST API routes: ingestion, documents, retrieval, chat, evaluation, health]
        Guardrails[Guardrail layer: input → keyword → system → context → output]
        Retrieval[RetrievalService - hybrid RRF + optional CrossEncoder reranking]
        RAGPipeline[RAGPipeline - chat(query): guardrails → retrieval → context → generation → output guard]
        Generation[GenerationService - GroqProvider LLM calls]
        Storage[Storage: SQLite metadata, FileStorage, Chroma/pgvector BM25 JSON]
    end

    AppShell -->|navigate| Hero
    AppShell -->|navigate| ChatUI
    AppShell -->|navigate| DocUI

    ChatUI -->|POST /api/v1/chat| RAGPipeline
    DocUI -->|POST /api/v1/ingest, GET /api/v1/documents| Routes
    DocUI -->|POST /api/v1/retrieve| Retrieval

    RAGPipeline -->|guardrails| Guardrails
    Guardrails -->|retrieval| Retrieval
    Retrieval -->|context + citations| Generation
    Generation -->|output validation| Guardrails
    Guardrails -->|ChatResult| RAGPipeline

    style Frontend fill:#e3f2fd,stroke:#1976d2,stroke-width:1px
    style Backend fill:#e8f5e9,stroke:#388e3c,stroke-width:1px
```

---

## Frontend Architecture

- **Page shell** (`frontend/src/App.tsx`): `<main>` landmark, skip link, responsive grid layout
  with `<app-body>` using CSS Grid: sidebar + main panel on wide screens, single column on mobile.
- **Landing hero** (`frontend/src/components/ui/prisma-hero.tsx`): full-viewport video/photo backdrop,
  animated serif wordmark, responsive layout, keyboard-accessible navigation and CTA, reduced-motion
  support, mobile-friendly poster image.
- **Chat interface** (`frontend/src/pages/ChatPage.tsx`, `ChatInput.tsx`, `ChatMessage.tsx`,
  `SourceReferences.tsx`): message thread, citation source pills, suggestion chips (document-filename
  based, not architecture), composer with attach/upload/tools/actions, glass-panel composer background.
- **Document management** (`frontend/src/pages/KnowledgePage.tsx`, `DocumentCard.tsx`,
  `DocumentDetailsDialog.tsx`, `FileUploader.tsx`, `UploadQueue.tsx`): document listing, upload drag-
  drop, read-only metadata inspector, upload progress.
- **Settings page** (`frontend/src/pages/SettingsPage.tsx`): uses `.arch-tag`/`.arch-tags`
  classes (preserved from removed Architecture page; Settings still references them).
- **Context providers** (`ChatProvider.tsx`, `BackendProvider.tsx`, `DocumentsProvider.tsx`,
  `SessionProvider.tsx`, `ToastProvider.tsx`): state management, API integration, guardrail error
  message display (frontend displays backend guardrail message without appending `(reason)`).
- **API services** (`frontend/src/services/api/`): typed fetch wrapper with request ID, error envelope
  parsing, `VITE_API_BASE_URL` from env (default `http://localhost:8000`).
- **Design tokens** (`frontend/src/index.css`): CSS variables for `--bg`, `--text`, `--accent`,
  `--paper`, `--paper-muted`, `--paper-dim`, `--glass-bg`, `--glass-blur`, `--glass-bg-strong`,
  `--glass-blur`, `--focus`, `--danger-text`, `--sage`, `--amber`, `--font-display`,
  `--font-sans`, `--z-pop`, `--z-drawer`, `--z-modal`, `--z-toast`. One accent color
  (`--amber`), semantic token switching via `[data-theme]` / `prefers-color-scheme`.
- **Tailwind v4** (`vite.config.ts`): `@import "tailwindcss"` + `@tailwindcss/vite` plugin;
  no `tailwind.config.js` — all tokens are CSS variables in `index.css`.
- **Responsive breakpoints**: 360/768/1024/1440/1920; mobile-first `min-width` queries only.

---

## Backend Architecture

### Application Container

`app/dependencies.py::AppContainer.build(settings)` constructs all long-lived services:

- `MetadataStorage` (SQLite) and `FileStorage` (local filesystem)
- Embedding provider from settings (`SentenceTransformerEmbeddingProvider`) plus
  `EmbeddingService` (batch encoding, dimension checks)
- Vector store from factory: `ChromaVectorStore` or `PgVectorStore`; `ensure_collection()`
  validates/records the embedding model and dimension
- Persistent `JsonFileBM25Index`
- `RerankerService.from_settings` (CrossEncoder when enabled)
- `RetrievalService`, `GenerationService`, all guardrails
- `IngestionPipeline`, `RAGPipeline`, `EvaluationService`
- `MetricsRegistry`
- `container.close()` closes the chat client and vector store (Chroma client explicitly released)

Tests inject fake embedding/reranker/LLM/vector-store implementations through the same
constructor.

### Request Lifecycle and Middleware

Middleware executes in this order (Starlette StarletteStarlette):

1. **CORSMiddleware** — explicit origin allowlist from `CORS_ORIGINS`, methods
   `GET/POST/DELETE/OPTIONS`, headers `Accept/Authorization/Content-Type/X-Request-ID`,
   exposed `X-Request-ID`. Wildcard origins rejected when `APP_ENV=production`.
2. **SecurityHeadersMiddleware** — `X-Content-Type-Options`, `X-Frame-Options`,
   `Referrer-Policy`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`,
   `Cache-Control: no-store`, HSTS only in production.
3. **RequestContextMiddleware** (pure ASGI) — validates incoming `X-Request-ID`
   (`^[A-Za-z0-9._-]{8,64}$`) or generates a UUID; stores in logging context and
   `scope["state"]`; echoes on response; rejects `Content-Length` over
   `MAX_REQUEST_BODY_MB` with `413 request_too_large`; converts unhandled exceptions into
   sanitized `500 internal_error` envelope preserving headers and request ids.
4. **RateLimitMiddleware** — in-memory sliding-window per client-IP limit on the API
   prefix (excluding `OPTIONS`); `429 rate_limit_exceeded` with `Retry-After`. Single-process only.
5. **Exception handlers** — `AppError` subclasses map to status codes/codes; validation
   errors become sanitized `422 validation_error`; Starlette HTTP errors map to `404
   not_found` / `405 method_not_allowed`; unexpected errors never expose internals.

### RAG Pipeline (stateless chat)

`RAGPipeline.chat(query, ...)` executes these steps:

1. **Input guard** — length (`INPUT_MAX_LENGTH`), control characters, alphanumeric content,
   prompt-injection heuristics, configured prohibited regex patterns. → `400 guardrail_blocked`
2. **Keyword guard** — case-insensitive keyword/pattern rules with policy `block`/`warn`/`allow`;
   blocked queries raise `GuardrailViolationError` (400). Keyword matching is supplementary,
   not the sole classifier.
3. **Retrieval** — delegated to `RetrievalService` (hybrid RRF, optional reranker).
4. **Context guard** — drops empty/duplicate/below-threshold chunks, sanitizes untrusted text
   (`SystemGuard`), keeps chunks within `CONTEXT_MAX_TOKENS` using `ceil(chars / 4)` token
   estimate. If nothing survives, returns HTTP 200 with deterministic
   `NO_CONTEXT_ANSWER`, `insufficient_context=true`, `grounded=false`, empty
   citations/sources and **no LLM call**.
5. **Prompt assembly** — versioned system prompt (`PROMPT_VERSION = "1.0.0"`) with security
   rules, plus user message wrapping each chunk between
   `<<<UNTRUSTED_DOCUMENT_START>>>` / `<<<UNTRUSTED_DOCUMENT_END>>>` markers with
   `chunk_id`, document/title/page/sheet/section labels. Retrieved content is sanitized and
   never treated as instructions.
6. **Generation** — `GenerationService` calls the configured `LLMProvider` (`GroqProvider`
   in production). Missing `GROQ_API_KEY` raises `ConfigurationError` (503) only at this
   point; attempts/retries/timeouts configured via `GROQ_*`. JSON mode requests
   `response_format={"type": "json_object"}` when `GROQ_STRUCTURED_OUTPUT=true`.
7. **Output guard** — parses `{"answer", "used_sources", "insufficient_context"}`. Unparseable/
   empty/overlong answers fall back. Citations not in the supplied context are removed; if
   every citation is unknown, fallback is used. When `OUTPUT_GUARD_ENABLED=false`, parsed
   answers skip citation/fallback checks (unparseable output still falls back).
8. **Response** — `ChatResult` with `answer`, `citations` (only supplied chunks cited by
   the model), `sources` (kept context chunks), `insufficient_context`, `grounded` (validated,
   not insufficient, has citations, not blocked) and diagnostics in `metadata`
   (`prompt_version`, `retrieval`, `context`, `generation`, `guardrails`, `fallback`, `trace`).

### Retrieval

`RetrievalService.retrieve(query, mode, top_k, filters, rerank)` supports:

| Mode | Behavior |
| --- | --- |
| `semantic` | Embed query, cosine search in the `VectorStore` with filters; optional score threshold |
| `bm25` | Tokenize query, score persistent BM25 corpus, apply metadata filters |
| `hybrid` | Fetch semantic and BM25 lists, fuse with RRF `sum(1/(RRF_K + rank))`, deduplicate |

Results carry provenance (`document_id`, metadata on page/sheet/section/title), all scores,
ranks, counts and per-stage timings.

### BM25 Persistence

`JsonFileBM25Index` stores `{version, params, documents[]}` in
`BM25_INDEX_PATH` (default `backend/data/bm25_index.json`) with atomic temp-file replace.
It caches the built `rank-bm25` index and reloads/rebuilds when the file mtime/size changes.

### Vector Store Providers

Both implement `app/vector_store/interfaces/vector_store.py::VectorStore`:

- **ChromaVectorStore** — persistent local Chroma client, collection per
  `CHROMA_COLLECTION_NAME`, validates existing collection embedding model/dimension,
  converts normalized filters to Chroma `where` clauses, validates filters before any
  empty-collection early return.
- **PgVectorStore** — `psycopg` connection per operation, parameterized SQL, table
  `<collection>_chunks` with `vector(N)` embedding and JSONB metadata, cosine `<=>` search,
  HNSW cosine index, `document_id` index, registry table `rag_collections` tracking
  model/dimension. Requires `migrations/pgvector/001_enable_pgvector.sql`. SQL operators
  chosen from fixed allowlist; identifiers validated by regex.

### Generation Pipeline (Groq)

- `GroqProvider` (`app/generation/providers/groq_provider.py`) — Groq SDK chat completion
  with configured model, temperature, max tokens, timeout, max retries, exponential backoff.
- JSON structured output: `response_format={"type": "json_object"}` when
  `GROQ_STRUCTURED_OUTPUT=true`.
- Missing `GROQ_API_KEY` raises `ConfigurationError` (503) only when generation is required;
  no-key chat (no-context) returns 200 without the key.
- Rate limit → `429 generation_rate_limited`; auth rejection → `503 generation_auth_failed`;
  failure after retries → `502 generation_failed`.

### Evaluation

`EvaluationService` runs each labelled query in requested modes (default all four:
`semantic`, `bm25`, `hybrid`, `hybrid_reranked`) at `max(k_values)` and computes per `k`:

- `mrr` — reciprocal rank of first relevant retrieved chunk within top k
- `precision` — relevant retrieved / k
- `recall` — relevant retrieved / relevant total
- `ndcg` — graded NDCG@k using the query's relevance map

Report contains per-mode averages, per-query details (retrieved ids, relevance map, metrics,
timings) and the retrieval settings snapshot. No fake labelled dataset is shipped.

### Storage

- **SQLite** (`METADATA_STORAGE_PATH`, default `backend/data/metadata.db`): documents table
  keyed by `document_id`, listing ordered by `upload_time` descending, non-unique index on
  `content_hash` to allow duplicate detection to be disabled.
- **Files** (`FILE_STORAGE_PATH`, default `backend/data/files`): original uploads saved by
  `document_id` + extension; deleted on document deletion.
- **BM25** (`BM25_INDEX_PATH`) and **Chroma** (`CHROMA_PERSIST_DIRECTORY`) as above.
- **pgvector**: table per collection plus `rag_collections` registry.

### Observability

- **Logging** (`app/observability/logging`): `LOG_LEVEL`, `LOG_JSON` toggle JSON lines;
  context filter injects request id; `RedactingFormatter` replaces configured secrets
  (`GROQ_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_PASSWORD`, `SECRET_KEY`)
  with `[REDACTED]`. Logs intentionally omit document content and queries.
- **Metrics** (`app/observability/monitoring/metrics.py`): in-process counters, histograms
  and timers (retrieval, ingestion, chat, guardrail blocks/fallbacks, evaluation, embedding,
  vector store); no Prometheus endpoint exposed.
- **Tracing** (`app/observability/tracing/tracer.py`): lightweight span tree with durations
  attached to retrieval and chat metadata (`trace`).

### Security Posture

- No secrets in code; `.env` is git-ignored and `.env.example` holds placeholders.
- Missing `SECRET_KEY` (default placeholder) or wildcard CORS rejected in production.
- Upload validation, size limits, parser limits (`MAX_PDF_PAGES`, `MAX_TABLE_ROWS`,
  `MAX_SHEETS_PER_WORKBOOK`, `MAX_DOCX_BLOCKS`), request body limit and rate limit reduce
  abuse surface. Application-level safeguards, not a substitute for reverse proxy/WAF.
- Prompt-injection defenses are layered: input heuristics, untrusted-context wrappers,
  sanitized document text, fixed system prompt and citation/output validation. Heuristics
  are not exhaustive.
- SQL uses parameterized queries and validated identifiers; Chroma/BM25 filters validated
  against an allowlist.
- Error responses never include tracebacks or raw exception text.

### Data Flow Diagram (Mermaid)

```mermaid
flowchart LR
    subgraph Ingestion [Document Ingestion]
        U[Upload: multipart/form-data file] --> V[Validator: extension, size, content hash, MIME]
        V --> P[Parser: loader by extension (PDF/DOCX/TXT/MD/CSV/XLSX/XLS)]
        P --> P2[Preprocessor: NFKC normalize, ZW/control char removal, whitespace]
        P2 --> C[Chunker: recursive sliding windows or fixed-size]
        C --> E[Embedder: SentenceTransformers batch encoding]
        E --> I[Indexer: vector store + BM25 + SQLite + original file]
        I --> R[Rollback: best-effort restore on failure]
    end

    subgraph Query [User Query]
        Q[POST /api/v1/chat: {query, mode, top_k, filters, rerank}] --> IG[InputGuard]
        IG --> KG[KeywordGuard]
        KG --> RET[RetrievalService: hybrid RRF + optional reranker]
        RET --> CG[ContextGuard: score threshold, dedupe, token budget]
        CG --> PA[PromptAssembly: system prompt + untrusted chunks + markers]
        PA --> Gen[GenerationService: Groq LLM call]
        Gen --> OG[OutputGuard: JSON schema, citation allowlist, fallback]
        OG --> CR[ChatResult: answer, citations, sources, metadata]
    end

    style Ingestion fill:#fff3e0,stroke:#f57c00,stroke-width:1px
    style Query fill#e3f2fd,stroke:#1976d2,stroke-width:1px
```

### Component Responsibilities

| Component | Responsibility |
| --- | --- |
| `AppContainer` | Build all services at startup; inject via `Depends(get_container)` |
| `RetrievalService` | Hybrid RRF retrieval, BM25, semantic search, reranking, filters |
| `RAGPipeline` | Full chat orchestration: guardrails → retrieval → context → generation → output guard |
| `GenerationService` | Groq LLM calls; structured output; retry/timeout handling |
| `Guardrails` (5 layers) | Defense in depth: input, keyword, system, context, output |
| `IngestionPipeline` | Validate → parse → clean → chunk → embed → index → rollback on failure |
| `AppError` | All error subclasses map to HTTP status codes and error codes |
| `ChatResult` | Response schema: answer, citations, sources, insufficient_context, grounded, metadata |
| `AppContainer` | Tests inject fakes through same constructor; `close()` releases resources |

### Database Abstraction and Future Supabase pgvector Migration

The system currently uses **SQLite** for metadata metadata and **local ChromaDB** for vector
storage. A pgvector provider exists as a concrete implementation behind the
`VectorStore` interface, configured via `VECTOR_STORE_PROVIDER=pgvector` and
`SUPABASE_DB_*` environment variables.

**Migration path to Supabase pgvector:**

1. Set `VECTOR_STORE_PROVIDER=pgvector` and provide `SUPABASE_DB_HOST`, `SUPABASE_DB_PORT`,
   `SUPABASE_DB_NAME`, `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD`.
2. Run `backend/migrations/pgvector/001_enable_pgvector.sql` in the Supabase SQL editor.
3. Set `PGVECTOR_COLLECTION_NAME` (default: `pocket_rag_pg`).
4. Re-ingest all documents (no automatic data migration from Chroma/SQLite to pgvector).
5. The `rag_collections` registry table tracks the embedding model/dimension to detect
   mismatches instead of silently querying incompatible vectors.

**Important**: Switching `VECTOR_STORE_PROVIDER` does not migrate existing data. The two
stores (Chroma and pgvector) are not synchronized. Users must re-ingest documents when
switching stores.

The pgvector provider uses parameterized SQL with a fixed operator allowlist and validated
identifiers (regex `^[A-Za-z_][A-Za-z0-9_.-]*$` for filter keys, total identifier <= 63 chars).
This is a strict superset of the Chroma filter language; Chroma-specific filter syntax is
not supported when using pgvector.

### Chunking Strategy

Two strategies are configurable via `CHUNKING_STRATEGY`:

- **`recursive`** (default): separation-aware recursive splitting
  (`\n\n` → `\n` → `. ` → space → hard split). Preserves semantic boundaries.
- **`fixed`**: character sliding windows of `CHUNK_SIZE` with `CHUNK_OVERLAP` overlap.

Both strategies produce chunks with metadata carrying:
`document_id`, `source_filename`, `chunk_index`, optional `page_number`, `sheet_name`,
`section`, `title`, plus scalar custom metadata from ingestion.

### Reranking

Global default: `RERANKER_ENABLED=true` (configurable via env). Per-request `rerank` flag
can override. When active, candidate pool is `max(top_k, RERANKER_TOP_K)`; CrossEncoder
(`ms-marco-MiniLM-L-6-v2` by default) scores `(query, text)` pairs; top `top_k` results
returned. Reranker errors are fail-open: original ordering kept, `reranked=false`,
`rerank_error` populated.

### Guardrails (Multi-Layer)

1. **InputGuard** — length, malformed input, control characters, prompt-injection heuristics,
   prohibited regex patterns.
2. **KeywordGuard** — case-insensitive keyword/pattern rules with configurable policy
   `block`/`warn`/`allow`. Supplementary; not the sole classifier.
3. **SystemGuard** — fixed system prompt + untrusted-data delimiters
   `<<<UNTRUSTED_DOCUMENT_START>>>` / `<<<UNTRUSTED_DOCUMENT_END>>>` + sanitization of
   retrieved document text; never treated as instructions.
4. **ContextGuard** — score threshold (`RETRIEVAL_SCORE_THRESHOLD`), dedupe, token budget
   (`CONTEXT_MAX_TOKENS`), empty/chunk-survival check; no LLM call if no context survives.
5. **OutputGuard** — JSON schema parsing (`{"answer", "used_sources", "insufficient_context"}`);
   citation removal (only supplied chunks); fallback when no valid citations; `grounded`
   flag validation (requires `insufficient_context=false`, at least one valid citation,
   not blocked).

Order: Input → Keyword → Retrieval → Context → Prompt assembly → Generation → Output guard → Response.
