# DECISIONS.md - Design Decisions

Short ADR-style record of choices and trade-offs in the project. Each entry is
irreversibly documented; newly documented assumptions are marked separately.

## D1. Stateless API and container wiring

**Decision:** Build one `AppContainer` during FastAPI lifespan and pass it to routes via
`Depends(get_container)`. Do not store chat history, sessions or per-user state.

**Why:** The spec requires a stateless RAG service; every `/chat` call is reproducible
from query + current index. Container injection lets tests substitute fake providers
without monkeypatching modules.

**Trade-off:** No multi-turn context; clients must include prior turns in the query if needed.

**Current status:** Implemented and verified. Tests inject fake providers successfully.

---

## D2. Provider abstractions for embeddings, reranking, LLM and vector store

**Decision:** Define abstract interfaces (`EmbeddingProvider`, `RerankerProvider`,
`LLMProvider`, `VectorStore`) and choose concrete implementations from settings/factory.
Backend code imports only the interface, never ChromaDB or psycopg.

**Why:** Chroma is the zero-setup default; pgvector is needed for Supabase/multi-instance
deployments. Provider independence lets tests run fully offline and makes swaps a config change.

**Trade-off:** Some provider-specific features (e.g. Chroma's full filter language) are
narrowed to a validated common filter subset.

**Current status:** Implemented. All retrieval code imports from
`app.vector_store.interfaces.vector_store` only.

---

## D3. ChromaDB default and pgvector migration

**Decision:** Default to persistent local Chroma plus SQLite; add a `psycopg` pgvector
provider with an explicit SQL migration (`migrations/pgvector/001_enable_pgvector.sql`)
and one table per collection plus a `rag_collections` registry.

**Why:** Local development should require no cloud credentials; pgvector offers a Supabase
path without depending on a hosted vector API. The registry detects embedding
model/dimension mismatches instead of silently querying incompatible vectors.

**Trade-off:** No automatic data migration between stores; users re-ingest when switching.

**Current status:** Implemented. pgvector provider exists; migration SQL file present.
No automatic migration — users re-ingest when switching.

---

## D4. Persistent BM25 as JSON corpus with rebuild-on-change

**Decision:** Persist BM25 documents (`chunk_id`, `document_id`, `text`, `metadata`) in
`BM25_INDEX_PATH` via atomic temp-file replace; rebuild `rank-bm25` in memory when the
file's mtime/size changes.

**Why:** `rank-bm25` has no native persistence. A readable JSON corpus survives restarts,
is independent of Chroma, supports reindex/delete deterministically, and allows another
process to observe updates. Atomic replace avoids torn writes.

**Trade-off:** Loading/rebuilding is O(corpus) after external file changes, and the whole
corpus is rewritten per mutation. Fine for Pocket-RAG-scale corpora, not for millions of chunks.

**Current status:** Implemented. `JsonFileBM25Index` in `app/retrieval/bm25/`.

---

## D5. Hybrid retrieval with RRF

**Decision:** Fuse semantic and BM25 ranked lists with Reciprocal Rank Fusion
`sum(1 / (RRF_K + rank))`, deduplicating by `chunk_id`, preserving each source's score
and rank.

**Why:** RRF combines incomparable score scales (cosine vs BM25) without tuning weights
and is robust to one retriever returning noisy candidates.

**Trade-off:** RRF ignores score magnitude; a chunk ranked slightly lower in both lists
can beat one ranked first in a single list. Per-source scores remain in the response for
diagnostics.

**Current status:** Implemented. `app/retrieval/hybrid/hybrid_retriever.py`.

---

## D6. Cross-encoder reranking with fail-open fallback

**Decision:** Rerank the top candidate pool (`max(top_k, RERANKER_TOP_K)`) with
`CrossEncoder` (`ms-marco-MiniLM-L-6-v2` by default). On model load/inference failure,
return the pre-rerank ordering with `reranked=false` and `rerank_error` populated.

**Why:** Reranking improves precision but should not take down retrieval; fail-open keeps
the service usable and makes the degradation observable instead of silent.

**Trade-off:** Failures may go unnoticed if clients ignore `rerank_error`; reranker model
download adds first-use latency and disk usage.

**Current status:** Implemented. `app/reranking/reranker_service.py`.

---

## D7. Separate metadata and content storage; transactional ingestion

**Decision:** Store metadata in SQLite, original files on disk, vectors in the configured
vector store, lexical index in JSON. On ingestion/reindex/delete failure, best-effort
rollback restores/removes each store.

**Why:** Keeps each concern simple and swappable; original files make reindex possible
without resending uploads. Rollback avoids orphaned vectors or metadata on partial failure.

**Trade-off:** Cross-store rollback is best-effort, not a distributed transaction; a process
crash between steps could leave inconsistent state for manual cleanup.

**Current status:** Implemented. `app/ingestion/ingestion_pipeline.py`.

---

## D8. Raw SQL (no ORM/migrations framework)

**Decision:** Use `sqlite3` directly for metadata and `psycopg` with parameterized SQL for
pgvector; use a plain SQL file for pgvector setup. Dependencies exclude SQLAlchemy/Alembic.

**Why:** The schema is two small tables; raw parameterized SQL keeps the dependency tree
smaller and the pgvector provider explicit. The schema validator script auto-detects
migrations but does not require Alembic.

**Trade-off:** Manual schema evolution for SQLite metadata; no migration history tool.

**Current status:** Implemented. No SQLAlchemy/Alembic in dependencies.

---

## D9. Ingestion validation and limits

**Decision:** Validate extension + magic/content signature (PDF `%PDF-`, OLE for XLS, ZIP
structure for DOCX/XLSX, decodable text for TXT/MD/CSV), sanitize filenames, enforce upload
size and per-format limits, reject empty/over-limit documents, and strip unsupported
extensions at config load.

**Why:** Prevents extension spoofing and resource-exhaustion documents before parsers run.

**Trade-off:** Some valid but unusually encoded text files (e.g. non-UTF-8/cp1252) may be
rejected; image-only PDFs need OCR and currently fail parsing.

**Current status:** Implemented. `app/ingestion/validation/file_validation.py`.

---

## D10. Lazy optional credentials

**Decision:** Validate `GROQ_API_KEY` only when generation is actually required; missing key
raises `ConfigurationError` (503) with a clear message. Readiness reports the LLM as
optional (`degraded=true`, `ok=false`, HTTP 200). pgvector credentials validated at
settings load only when `VECTOR_STORE_PROVIDER=pgvector`.

**Why:** Ingestion, retrieval, evaluation and no-context chat work without any external
credentials; CI and local dev do not need secrets.

**Trade-off:** Misconfiguration of the Grok key is discovered on the first grounded chat
rather than at startup.

**Current status:** Implemented.

---

## D11. No-context behavior

**Decision:** If retrieval returns nothing or the context guard keeps no chunks,
`/chat` returns HTTP 200 with `NO_CONTEXT_ANSWER`, `insufficient_context=true`,
`grounded=false`, empty citations/sources and `metadata.fallback="no_relevant_context"`;
no LLM call is made.

**Why:** An empty answer is not an error; it avoids hallucination and unnecessary cost.

**Current status:** Implemented.

---

## D12. Guardrails at multiple layers

**Decision:** Compose input guard (length, malformed input, injection heuristics, prohibited
regex), keyword guard (configurable rules/policy), system guard (fixed system prompt +
untrusted-data delimiters + sanitization), context guard (score threshold, dedupe, token
budget) and output guard (JSON schema, citation allowlist, fallbacks).

**Why:** Defense in depth against prompt injection and ungrounded answers; each guard is
deterministic and unit-testable.

**Trade-off:** Keyword/regex heuristics have false positives/negatives; `block` vs `warn`
policy on keyword rules is configurable. Guardrails cannot guarantee LLM truthfulness.

**Current status:** Implemented. All 5 guardrail layers in `app/guardrails/`.

---

## D13. Standard error envelope and sanitization

**Decision:** All errors use `{"error":{"code","message","request_id","details?"}}`.
Validation errors expose only `{loc,msg,type}`; unexpected exceptions return a generic 500.
Request IDs are validated (`^[A-Za-z0-9._-]{8,64}$`) or regenerated, echoed in headers and
logs. Unhandled exceptions are caught inside request-context middleware so 500 responses
still carry request ids and security headers.

**Why:** Stable client error handling and no internal detail leakage; traceability across
logs and responses.

**Current status:** Implemented.

---

## D14. Middleware ordering and operational safeguards

**Decision:** Order CORS → SecurityHeaders → RequestContext → RateLimit → Exception handling.
Enforce request body limit from `Content-Length`, per-IP in-memory sliding window rate limit
(configurable, 0 disables), CORS allowlist and production HSTS.

**Why:** Security headers/CORS must apply to error responses too; request id must be
available to rate-limit and error paths. Pure-ASGI request-context middleware can wrap
413 responses and exception envelopes consistently.

**Trade-off:** Rate limiter is not distributed and can be bypassed by spoofed forwarding
headers if deployed without a trusted proxy configuration.

**Current status:** Implemented.

---

## D15. Evaluation modes and missing default dataset

**Decision:** Evaluate `semantic`, `bm25`, `hybrid` and `hybrid_reranked` with
MRR/Precision/Recall/NDCG at configurable k, accepting inline datasets or a JSON file.
Do not ship a fabricated `evaluation_dataset.json`; absence returns a clear 400 error.

**Why:** Metrics are only meaningful against real labelled chunk ids for the user's corpus.
Shipping fake labels would give misleading numbers.

**Trade-off:** Out-of-the-box `/evaluate` without inline labels requires the user to create
a dataset file first (format documented in `evaluation/datasets/README.md`).

**Current status:** Implemented. No default dataset shipped.

---

## D16. Observability without external vendors

**Decision:** Structured logging with request-id context and secret redaction, in-process
metrics registry and lightweight tracing spans attached to responses; no external APM or
Prometheus dependency.

**Why:** Keeps the service self-contained and testable offline while providing useful
diagnostics (`timings_ms`, `counts`, `trace`, access logs).

**Trade-off:** Metrics are lost on restart and not exposed via an HTTP scrape endpoint.

**Current status:** Implemented.

---

## D17. Testing strategy and opt-in real-service tests

**Decision:** Default pytest suite uses deterministic fakes and isolated temporary paths;
real Sentence Transformers/CrossEncoder/Chroma and live pgvector tests are marked
`requires_model` / `requires_postgres` and skipped unless `RUN_MODEL_TESTS=1` /
`RUN_POSTGRES_TESTS=1`.

**Why:** CI and contributor runs stay fast, offline and credential-free while real
integration coverage remains available when explicitly requested.

**Trade-off:** Chroma directories use a session temp root with best-effort cleanup because
Chroma on Windows can hold file handles.

**Current status:** Implemented.

---

## Newly Documented Assumptions (not historical decisions)

These are assumptions verified against the current codebase as of this documentation
writing. They are not part of the verified ADR record above but are included for
contributor awareness:

- **A1.** The frontend `VITE_API_BASE_URL` environment variable defaults to
  `http://localhost:8000`; changing it requires updating `frontend/.env.example`.
- **A2.** Guardrail refusal messages from the backend are displayed by the frontend without
  appending `(reason)` — the `(reason)` suffix is stripped on the frontend side.
- **A3.** Guest users can ingest documents and chat without authentication; the service
  must be placed behind an authenticated gateway for production deployment.
- **A4.** ChromaDB persistence directory (`CHROMA_PERSIST_DIRECTORY`, default `./chroma_data`)
  is git-ignored; re-creation on fresh clone is expected.
- **A5.** The `ARCHITECTURE.md` `.arch-tag`/`.arch-tags` CSS classes are used by the
  Settings page and were preserved when the Architecture page/tab was removed.
