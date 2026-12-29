# Pocket-RAG Backend

Stateless Python 3.13 / FastAPI backend for document ingestion, hybrid retrieval,
reranking, retrieval evaluation and grounded answer generation.

## Features

- **Ingestion:** PDF (PyMuPDF), DOCX (python-docx), TXT/Markdown, CSV, XLSX
  (openpyxl via pandas) and XLS (xlrd via pandas), with validation, duplicate
  detection, resource limits, persistent SQLite metadata and original file storage.
- **Preprocessing:** Unicode NFKC normalization, control-character removal, whitespace
  cleanup, metadata/title extraction and structured segments (pages, sheets, sections).
- **Chunking:** recursive (default, separator-aware) or fixed-size sliding windows with
  overlap, preserving page/sheet/section provenance.
- **Embeddings:** Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`,
  384 dimensions by default), lazy-loaded once per process, batched and L2-normalized.
- **Vector store:** provider-agnostic interface with local **ChromaDB** (default) and
  **Supabase PostgreSQL + pgvector** providers. Retrieval never imports ChromaDB.
- **Lexical retrieval:** persistent JSON-backed BM25 index (`rank-bm25`: Okapi default,
  Plus and L variants) rebuilt on change and reloaded when modified.
- **Hybrid retrieval:** Reciprocal Rank Fusion (`1 / (k + rank)`) of semantic and BM25
  results; optional CrossEncoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`)
  with fail-open fallback and explicit `reranked` / `rerank_error` diagnostics.
- **Evaluation:** MRR, Precision@k, Recall@k and NDCG@k across `semantic`, `bm25`,
  `hybrid` and `hybrid_reranked` modes for inline or file-based labelled datasets.
- **Generation:** Groq chat completions with JSON structured output, retries and
  timeouts; strict grounded-answer prompt with untrusted-context delimiters.
- **Guardrails:** input validation and prompt-injection heuristics, configurable
  keyword/regex rules (`block`/`warn`/`allow`), context filtering/sanitization/token
  budgeting, output schema/citation validation and deterministic fallbacks.
- **Observability:** structured JSON or key=value logs with request-id propagation and
  secret redaction, in-process counters/histograms/timers, request tracing spans and
  access logs.
- **API hardening:** consistent error envelope, request-id validation, security headers,
  CORS allowlist, in-memory per-IP rate limiting, request body size limit, sanitized 422/500.
- **No conversation history:** every `/chat` request is independent and stateless.

## Requirements

- Python 3.13 recommended (pinned dependencies require Python >= 3.11; CI uses 3.13).
- No database server or credentials are required for the default Chroma + SQLite setup.
- `GROQ_API_KEY` is required only when `POST /api/v1/chat` needs to call the LLM.
- A Supabase/PostgreSQL database with the `vector` extension is required only when
  `VECTOR_STORE_PROVIDER=pgvector`.

## Setup (Windows Git Bash from repository root)

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r backend/requirements-dev.txt
cp backend/.env.example backend/.env
```

On macOS/Linux use `.venv/bin/activate`. Runtime-only installs use
`python -m pip install -r backend/requirements.txt`.

Edit `backend/.env` (never commit it). Missing Groq credentials or Supabase values are
fine for local Chroma retrieval/ingestion.

### pgvector (optional)

1. In the Supabase SQL editor (or with `psql`), run:
   `backend/migrations/pgvector/001_enable_pgvector.sql`.
2. Fill `SUPABASE_DB_HOST`, `SUPABASE_DB_PORT`, `SUPABASE_DB_NAME`,
   `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD` in `backend/.env`.
3. Set `VECTOR_STORE_PROVIDER=pgvector` and `PGVECTOR_COLLECTION_NAME`.
4. Keep `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` consistent with the collection;
   mismatches return a 409-style configuration error.

The pgvector provider connects directly with `psycopg`; `SUPABASE_URL` and
`SUPABASE_SERVICE_ROLE_KEY` are reserved placeholders and are not used.

## Run

From `backend/` with the repository virtualenv:

```bash
../.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`
- Liveness: `GET http://localhost:8000/health`
- Readiness: `GET http://localhost:8000/health/ready`

On first ingestion/retrieval the embedding model and (when enabled) reranker models are
downloaded from Hugging Face into the local cache. Set `EMBEDDING_DEVICE=cuda` or
`RERANKER_DEVICE=cuda` to use a GPU; the default is CPU.

## Quick start examples

```bash
# Ingest a document (201; 200 when identical content already exists)
curl -X POST http://localhost:8000/api/v1/ingest \
  -F "file=@handbook.pdf" \
  -F 'metadata={"category":"hr","author":"People Team"}'

# Ingest a batch (up to 20 files; per-file failures do not abort the batch)
curl -X POST http://localhost:8000/api/v1/ingest/batch \
  -F "files=@handbook.pdf" -F "files=@policy.md"

# List documents
curl "http://localhost:8000/api/v1/documents?limit=20&offset=0"

# Retrieve without generation (hybrid + rerank by default)
curl -X POST http://localhost:8000/api/v1/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"How many annual leave days?","mode":"hybrid","top_k":5,"rerank":true}'

# Stateless RAG chat (requires GROQ_API_KEY)
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"query":"How many annual leave days?","mode":"hybrid","top_k":5}'

# Evaluate retrieval against inline labels
curl -X POST http://localhost:8000/api/v1/evaluate \
  -H "Content-Type: application/json" \
  -d '{"dataset":{"name":"smoke","queries":[{"query":"annual leave","relevant_chunk_ids":["<chunk-id>"]}]},"k_values":[1,3]}'
```

See [`API.md`](API.md) for the full endpoint contract and response models.

## Configuration

All settings are environment variables loaded by `pydantic-settings` from `backend/.env`.
See [`CONFIGURATION.md`](CONFIGURATION.md) for every variable, defaults, credential
sources and validation rules. Key variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | `development` / `testing` / `staging` / `production` |
| `GROQ_API_KEY` | _(empty)_ | Groq key, required only for LLM generation |
| `VECTOR_STORE_PROVIDER` | `chroma` | `chroma` or `pgvector` |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model id |
| `RERANKER_ENABLED` | `true` | Enable cross-encoder reranking |
| `EVALUATION_DATASET_PATH` | `./evaluation/datasets/evaluation_dataset.json` | Default evaluation file |

Relative paths resolve against `backend/`, not the current working directory.

## Tests and checks

Run from `backend/`:

```bash
../.venv/Scripts/python.exe -m ruff check .
../.venv/Scripts/python.exe -m mypy .
../.venv/Scripts/python.exe -m pytest -q
```

Default test run is fully offline: it uses deterministic fake embedding, reranker,
LLM and in-memory vector store implementations, plus an isolated temporary Chroma
store for persistence tests. No Groq key or network access is needed.

Opt-in real-service tests are marked and skipped unless enabled:

```bash
RUN_MODEL_TESTS=1 ../.venv/Scripts/python.exe -m pytest -q -m requires_model tests/test_real_models.py
RUN_POSTGRES_TESTS=1 ../.venv/Scripts/python.exe -m pytest -q -m requires_postgres tests/test_real_models.py
```

- `requires_model` downloads real Sentence Transformers / CrossEncoder weights and
  exercises real Chroma persistence and the full pipeline.
- `requires_postgres` reads `SUPABASE_DB_HOST`, `SUPABASE_DB_USER`,
  `SUPABASE_DB_PASSWORD` (and optional `SUPABASE_DB_PORT`, `SUPABASE_DB_NAME`) from
  the environment, requires the `vector` extension, and cleans up its temporary table
  and registry row. It skips when variables are missing or the database is unreachable.

## Module layout

```text
backend/
├── app/
│   ├── main.py                  # FastAPI app factory, middleware, routers
│   ├── config.py                # pydantic-settings configuration
│   ├── dependencies.py          # AppContainer wiring and FastAPI dependency
│   ├── lifespan.py              # Startup/shutdown container lifecycle
│   ├── api/
│   │   ├── routes/              # health, ingestion, documents, retrieval, chat, evaluation
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── middleware/          # request context, security headers, rate limiting
│   │   └── error_handlers.py    # Standard error envelope + sanitized errors
│   ├── ingestion/               # validation, loaders, domain models
│   ├── preprocessing/           # cleaning, normalization, metadata extraction
│   ├── chunking/                # recursive and fixed-size chunkers
│   ├── embeddings/              # embedding service + Sentence Transformers provider
│   ├── vector_store/            # VectorStore interface, Chroma and pgvector providers
│   ├── retrieval/               # semantic, BM25, hybrid RRF, orchestration
│   ├── reranking/               # reranker service + CrossEncoder provider
│   ├── evaluation/              # dataset schema/loader, metrics, evaluation service
│   ├── generation/              # LLM models, versioned prompt, Groq provider, service
│   ├── guardrails/              # input, keyword, system, context and output guards
│   ├── pipeline/                # ingestion and RAG pipelines
│   ├── storage/                 # SQLite metadata store, local file store
│   ├── observability/           # logging, redaction, metrics, tracing
│   └── utils/                   # errors, identifiers, serialization
├── evaluation/datasets/         # Dataset format docs; no fabricated labelled dataset
├── migrations/pgvector/         # SQL migration for the pgvector provider
├── tests/                       # Unit, integration, API and opt-in real-service tests
├── .env.example                 # Environment template (never commit .env)
├── pyproject.toml               # pytest, ruff and mypy configuration
├── requirements.txt             # Pinned runtime dependencies
├── requirements-dev.txt         # Runtime + test/dev dependencies
├── ARCHITECTURE.md              # Component design and data flow
├── API.md                       # Endpoint reference and response examples
├── CONFIGURATION.md             # Every environment variable
├── DECISIONS.md                 # Design decisions and trade-offs
└── TODO.md                      # Known limitations and future work
```

## Persistence

By default the backend writes all local state under `backend/` (git-ignored):

- `./data/files/` — original uploaded files
- `./data/metadata.db` — SQLite document metadata
- `./data/bm25_index.json` — persistent BM25 corpus
- `./chroma_data/` — ChromaDB persistent collection
- `./evaluation/datasets/evaluation_dataset.json` — optional default evaluation dataset

Delete these paths to reset local state. No conversation history is stored anywhere.
