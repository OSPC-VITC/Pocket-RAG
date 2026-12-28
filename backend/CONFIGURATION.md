# Configuration

All settings are environment variables read by `app/config.py::Settings`
(pydantic-settings). Values are loaded from `backend/.env` and can be overridden by
process environment variables. Copy `backend/.env.example` to `backend/.env`; `.env` is
git-ignored. **Never commit real secrets.**

- Variable names are case-insensitive.
- List-valued settings accept a comma-separated string or a JSON array
  (`["a","b"]`). Blank input means an empty list.
- Relative paths resolve against `backend/`, regardless of the working directory.
- Invalid values (bad regex, overlap >= chunk size, unknown provider/policy, missing
  pgvector credentials, production wildcard CORS or default `SECRET_KEY`) fail startup
  with a validation message.

## Credentials and where to get them

| Variable | Required when | Source |
| --- | --- | --- |
| `GROQ_API_KEY` | `POST /api/v1/chat` needs to generate an answer | Groq Console → API Keys: https://console.groq.com/keys. Leave empty for ingestion/retrieval/evaluation; `/chat` returns `503 configuration_error` only if generation is actually invoked (a no-context chat returns 200 without the key). |
| `SUPABASE_DB_HOST`, `SUPABASE_DB_PORT`, `SUPABASE_DB_NAME`, `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD` | `VECTOR_STORE_PROVIDER=pgvector` | Supabase Dashboard → Project Settings → Database (connection details / session pooler). Used directly by `psycopg`. Requires the `vector` extension (run `migrations/pgvector/001_enable_pgvector.sql`). |
| `SECRET_KEY` | Must be a strong non-default value when `APP_ENV=production` | Generate with a password manager or e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Not currently used for signing; reserved for future auth/session features and included in log redaction. |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Not used by current code | Reserved placeholders from the initial stack; the pgvector provider does **not** read them. Kept redacted when configured. |

No credential is needed for the default Chroma + SQLite + local BM25 setup.

## A. Application

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `Pocket-RAG` | Service name in health responses, OpenAPI title and logs. |
| `APP_ENV` | `development` | One of `development`, `testing`, `staging`, `production`. Production requires strong `SECRET_KEY` and explicit `CORS_ORIGINS`. |
| `DEBUG` | `false` | Reserved; parsed but currently unused. Does not enable debug error output. |
| `API_V1_PREFIX` | `/api/v1` | Route prefix for ingestion/documents/retrieval/chat/evaluation. Must be non-empty and not `/`; a leading `/` is added if missing. |
| `SECRET_KEY` | `change-me-in-development` | Reserved secret; rejected as default/empty when `APP_ENV=production`. Redacted from logs. |
| `LOG_LEVEL` | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |
| `LOG_JSON` | `false` | `true` emits single-line JSON logs; `false` emits key=value text. Secrets are redacted either way. |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated origins or JSON array. Trailing slashes stripped; `*` rejected in production. |

## B. Groq generation

| Variable | Default | Description |
| --- | --- | --- |
| `GROQ_API_KEY` | _(empty)_ | Groq API key. Lazy validation: only checked when an LLM call is made. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq chat model id. |
| `GROQ_TEMPERATURE` | `0.1` | 0.0–2.0. |
| `GROQ_MAX_TOKENS` | `1024` | > 0. |
| `GROQ_TIMEOUT` | `30` | Seconds per request (> 0). |
| `GROQ_MAX_RETRIES` | `2` | 0–10 retries for transient errors/rate limits. |
| `GROQ_RETRY_BACKOFF_SECONDS` | `0.5` | Exponential backoff base; `Retry-After` (capped at 60s) is honored when present. |
| `GROQ_STRUCTURED_OUTPUT` | `true` | Request `response_format={"type":"json_object"}` from Groq. |

## C. Embeddings

| Variable | Default | Description |
| --- | --- | --- |
| `EMBEDDING_PROVIDER` | `sentence_transformers` | Only `sentence_transformers` (`sentence-transformer`, `st` aliases) is supported. |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Sentence Transformers model name/path. Changing model requires matching `EMBEDDING_DIMENSION` and reindexing/using a fresh collection. |
| `EMBEDDING_DEVICE` | `cpu` | `cpu`, `cuda`, `mps` (passed to Sentence Transformers). |
| `EMBEDDING_BATCH_SIZE` | `32` | Batch size > 0 for document encoding. |
| `EMBEDDING_DIMENSION` | `384` | Must match model output dimension; mismatch raises an embedding/vector-store error. |

## D. Vector database

| Variable | Default | Description |
| --- | --- | --- |
| `VECTOR_STORE_PROVIDER` | `chroma` | `chroma` or `pgvector`. Switching does not migrate existing data. |
| `CHROMA_PERSIST_DIRECTORY` | `./chroma_data` | Chroma persistent directory. |
| `CHROMA_COLLECTION_NAME` | `pocket_rag` | Chroma collection name; bound to the embedding model/dimension on first creation. |
| `SUPABASE_URL` | _(empty)_ | Reserved; unused by pgvector provider. |
| `SUPABASE_SERVICE_ROLE_KEY` | _(empty)_ | Reserved; unused by pgvector provider; redacted from logs. |
| `SUPABASE_DB_HOST` | _(empty)_ | PostgreSQL host; required for `pgvector`. |
| `SUPABASE_DB_PORT` | `5432` | 1–65535. |
| `SUPABASE_DB_NAME` | `postgres` | Database name. |
| `SUPABASE_DB_USER` | _(empty)_ | Required for `pgvector`. |
| `SUPABASE_DB_PASSWORD` | _(empty)_ | Required for `pgvector`; redacted from logs. |
| `PGVECTOR_COLLECTION_NAME` | `pocket_rag_pg` | `^[A-Za-z_][A-Za-z0-9_]{0,50}$`; creates table `<name>_chunks` (total identifier <= 63 chars) and a `rag_collections` row. |

## E. Chunking

| Variable | Default | Description |
| --- | --- | --- |
| `CHUNKING_STRATEGY` | `recursive` | `recursive` (separator-aware, default) or `fixed` (character windows). |
| `CHUNK_SIZE` | `1000` | Characters per chunk (> 0). |
| `CHUNK_OVERLAP` | `150` | Overlap characters (>= 0, must be < `CHUNK_SIZE`). |

## F. Retrieval and reranking

| Variable | Default | Description |
| --- | --- | --- |
| `SEMANTIC_TOP_K` | `10` | Default final/candidate count for `semantic` (1–200). |
| `BM25_TOP_K` | `10` | Default for `bm25` (1–200). |
| `HYBRID_TOP_K` | `10` | Default for `hybrid` (1–200). |
| `RRF_K` | `60` | RRF constant in `1 / (k + rank)` (> 0). |
| `RERANKER_ENABLED` | `true` | Global default; per-request `rerank` can override. |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | CrossEncoder model name/path. |
| `RERANKER_DEVICE` | `cpu` | `cpu`, `cuda`, `mps`. |
| `RERANKER_TOP_K` | `5` | Minimum rerank candidate pool and default rerank output limit (1–100). |
| `RETRIEVAL_SCORE_THRESHOLD` | `0.0` | Semantic score threshold; lower-scoring semantic hits and contexts are dropped. |

## G. Guardrails

| Variable | Default | Description |
| --- | --- | --- |
| `INPUT_MAX_LENGTH` | `2000` | Max query characters for `/chat` (> 0). Longer queries are blocked by input guard. |
| `KEYWORD_GUARD_ENABLED` | `true` | When false, `KEYWORD_BLOCKLIST` / `KEYWORD_PATTERNS` are ignored. |
| `KEYWORD_BLOCKLIST` | _(empty)_ | Comma-separated case-insensitive keywords or JSON array. Matched as escaped substrings. |
| `KEYWORD_PATTERNS` | _(empty)_ | Regular expressions (case-insensitive) or JSON array; validated at startup. |
| `KEYWORD_GUARD_POLICY` | `block` | `block`, `warn` or `allow` applied to blocklist/pattern matches. |
| `INPUT_PROHIBITED_PATTERNS` | _(empty)_ | Regexes (case-insensitive) that always block a query; validated at startup. |
| `CONTEXT_MAX_TOKENS` | `3000` | Estimated token budget for retrieved context sent to LLM (`ceil(chars / 4)`). |
| `OUTPUT_GUARD_ENABLED` | `true` | When false, parsed JSON answers skip citation/fallback validation; unparseable output still falls back. Keep true in production. |

## H. Ingestion limits

| Variable | Default | Description |
| --- | --- | --- |
| `MAX_UPLOAD_SIZE_MB` | `20` | Max per-file upload size; larger files return `413 file_too_large`. |
| `ALLOWED_EXTENSIONS` | `.pdf,.docx,.txt,.md,.markdown,.csv,.xlsx,.xls` | Comma list or JSON array; must be a non-empty subset of supported extensions. Uploads must also pass content/MIME consistency validation. |
| `DUPLICATE_DETECTION_ENABLED` | `true` | Identical SHA-256 content returns existing document with `status="duplicate"`. When false, duplicates are stored as new documents. |
| `MAX_PDF_PAGES` | `500` | PDF page limit (> 0). |
| `MAX_TABLE_ROWS` | `50000` | Row limit for CSV/XLSX/XLS tables (> 0). |
| `MAX_SHEETS_PER_WORKBOOK` | `50` | Workbook sheet limit (> 0). |
| `MAX_DOCX_BLOCKS` | `100000` | DOCX paragraph/table block limit (> 0). |

## I. Persistent BM25 index

| Variable | Default | Description |
| --- | --- | --- |
| `BM25_INDEX_PATH` | `./data/bm25_index.json` | JSON corpus file; atomically replaced on updates and reloaded when mtime/size changes. |
| `BM25_TOKENIZATION` | `simple` | `simple` (lowercase alphanumeric word tokens) or `whitespace`. |
| `BM25_K1` | `1.5` | Term saturation parameter (>= 0). |
| `BM25_B` | `0.75` | Length normalization (0–1). |
| `BM25_VARIANT` | `okapi` | `okapi`, `plus` or `l`. |

## J. Retrieval evaluation

| Variable | Default | Description |
| --- | --- | --- |
| `EVALUATION_TOP_K` | `5` | Default k when request omits `k_values` (1–100). |
| `EVALUATION_DATASET_PATH` | `./evaluation/datasets/evaluation_dataset.json` | Default dataset file for `POST /evaluate` when no inline dataset is provided. The file is intentionally not committed; missing file returns `400 evaluation_failed`. |

## K. Local persistence

| Variable | Default | Description |
| --- | --- | --- |
| `FILE_STORAGE_PATH` | `./data/files` | Directory for original uploaded files (stores `<document_id><ext>`). |
| `METADATA_STORAGE_PATH` | `./data/metadata.db` | SQLite database file for document metadata. |

## L. Operational limits

| Variable | Default | Description |
| --- | --- | --- |
| `RATE_LIMIT_PER_MINUTE` | `120` | Requests per client IP per 60s on the API prefix; `0` disables. In-memory and single-process; resets on restart and is not shared across workers. |
| `MAX_REQUEST_BODY_MB` | `100` | Maximum HTTP request body enforced from `Content-Length` (returns `413 request_too_large`). |

## Runtime notes

- `GROQ_API_KEY` is the only credential needed for generation. Missing it does not block
  startup or health checks; readiness reports `degraded=true` with `llm.ok=false`.
- Changing `EMBEDDING_MODEL` or `EMBEDDING_DIMENSION` against an existing Chroma/pgvector
  collection raises a dimension/model mismatch instead of silently mixing vectors.
  Use a new collection name or delete existing local data and re-ingest.
- `backend/.env` in this workspace contains safe placeholders only. Provide real values
  via your shell environment or a local untracked `.env`.
