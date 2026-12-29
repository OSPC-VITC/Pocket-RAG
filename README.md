# Pocket-RAG

![Pocket-RAG Header](frontend/public/readme/header.png)

**Pocket-RAG** is a lightweight, stateless retrieval-augmented generation (RAG) project
organized as a Python FastAPI backend (`backend/`) and a TypeScript React frontend
(`frontend/`). The repository includes CI/CD workflows, Dependabot, schema validation,
and comprehensive documentation for both contributors and AI coding agents.

---

## Key Features

| Layer | Capabilities |
| --- | --- |
| **Backend RAG service** (`backend/app/`) | Document ingestion and rollback-safe indexing; hybrid retrieval (semantic + persistent BM25 via RRF); CrossEncoder reranking with fail-open fallback; versioned grounded prompts; multi-layer guardrails; stateless `/chat` with citations |
| **Provider abstraction** | ChromaDB local persistence by default; optional PostgreSQL/Supabase pgvector provider with SQL migration |
| **Evaluation** | Inline or file-based labelled datasets across `semantic`, `bm25`, `hybrid`, and `hybrid_reranked` modes with MRR, Precision, Recall and NDCG at configurable k |
| **Safety by default** | No hardcoded secrets, `.env` git-ignored, `.env.example` templates, sanitized error envelopes, request IDs, security headers, CORS allowlist, body-size limit and in-memory rate limiting |
| **Frontend landing hero** (`frontend/src/components/ui/prisma-hero.tsx`) | Full-viewport video/photo backdrop, animated serif wordmark, responsive layout, keyboard-accessible navigation and CTA, reduced-motion support and mobile-friendly poster image |
| **CI** | `Frontend CI`, `Backend CI`, and `Schema Validation` GitHub Actions workflows on pushes and pull requests to `main` |
| **Pinned dependencies** | `backend/requirements.txt` (runtime) and `backend/requirements-dev.txt` (tests/lint/type-check/schema validation) |
| **Weekly Dependabot updates** | Python (`pip`), frontend (`npm`) and GitHub Actions |

---

## Tech Stack

| Layer | Stack / tooling | Notes |
| --- | --- | --- |
| **Backend runtime** | Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings | Pinned in `backend/requirements.txt` |
| **RAG stack** | Sentence Transformers, ChromaDB, rank-bm25, Groq SDK, psycopg (pgvector) | Providers selected via env |
| **Document parsing** | PyMuPDF, python-docx, pandas + openpyxl/xlrd | PDF, DOCX, TXT/MD, CSV, XLSX, XLS |
| **Backend persistence** | SQLite metadata + local file storage + persistent JSON BM25 + Chroma/pgvector | No SQLAlchemy/Alembic; raw parameterized SQL |
| **Backend dev tools** | pytest, pytest-asyncio, httpx, ruff, mypy | Pinned in `backend/requirements-dev.txt` |
| **Frontend** | React 19, Vite 8, TypeScript 7, Tailwind CSS v4 (`@tailwindcss/vite`), shadcn/ui (`radix-nova`), framer-motion, lucide-react | `frontend/`, npm 11, Node.js 24 |
| **Frontend fonts** | Geist Variable (UI/body), Instrument Serif (display) | Self-hosted via `@fontsource` packages |
| **Frontend tooling** | oxlint, Vitest 5, Testing Library, jsdom | `npm run lint`, `typecheck`, `test`, `build` |
| **Schema validation** | `scripts/validate_schemas.py`, jsonschema, openapi-spec-validator, PyYAML, `tsc --noEmit` | Auto-skips missing artifacts |
| **CI/CD & deps** | GitHub Actions, Dependabot | `.github/workflows/ci.yml`, `.github/dependabot.yml` |

---

## Architecture

```text
frontend/ (React + Vite + TypeScript + Tailwind + shadcn/ui)
   │  landing hero at /, HTTP base URL via VITE_API_BASE_URL
   ▼
backend/ (FastAPI service)
   ├── REST API + Pydantic schemas (ingestion, documents, retrieval, chat, evaluation, health)
   ├── ingestion → preprocessing → chunking → embeddings → vector store + BM25 + SQLite
   ├── hybrid RRF retrieval → optional CrossEncoder reranking
   ├── guardrails → context budget → Groq generation → output validation/citations
   └── local persistence under ./data and ./chroma_data (git-ignored)
```

Detailed backend documentation lives in `backend/`:

- [`backend/README.md`](backend/README.md) — setup, run, tests, module layout
- [`backend/ARCHITECTURE.md`](backend/ARCHITECTURE.md) — component design and data flow
- [`backend/API.md`](backend/API.md) — endpoints, schemas, error codes and examples
- [`backend/CONFIGURATION.md`](backend/CONFIGURATION.md) — every environment variable
- [`backend/DECISIONS.md`](backend/DECISIONS.md) — design decisions and trade-offs
- [`backend/TODO.md`](backend/TODO.md) — known limitations and future work
- [`backend/evaluation/datasets/README.md`](backend/evaluation/datasets/README.md) — evaluation dataset format

---

## Repository Structure

```text
Pocket-RAG/
├── .github/
│   ├── dependabot.yml          # Weekly pip, npm and github-actions updates
│   └── workflows/
│       └── ci.yml              # Frontend CI, Backend CI, Schema Validation
├── backend/
│   ├── app/                    # FastAPI application (api, ingestion, preprocessing,
│   │                           # chunking, embeddings, vector_store, retrieval, reranking,
│   │                           # evaluation, generation, guardrails, pipeline, storage,
│   │                           # observability, utils)
│   ├── evaluation/datasets/    # Dataset format docs; no fabricated dataset
│   ├── migrations/pgvector/    # 001_enable_pgvector.sql for Supabase/PostgreSQL
│   ├── tests/                  # Unit, pipeline, API and opt-in real-model/Postgres tests
│   ├── .env.example            # Commented environment template (placeholders only)
│   ├── pyproject.toml          # pytest, ruff and mypy configuration
│   ├── requirements.txt        # Pinned runtime dependencies
│   ├── requirements-dev.txt    # Runtime + dev/test dependencies
│   ├── README.md, ARCHITECTURE.md, API.md, CONFIGURATION.md, DECISIONS.md, TODO.md
├── frontend/
│   ├── .env.example            # Starter frontend environment variables
│   ├── components.json         # shadcn/ui config (radix-nova, Tailwind v4, @/* aliases)
│   ├── index.html
│   ├── package.json            # React/Vite/TS/Tailwind/shadcn + test/lint scripts
│   ├── package-lock.json       # npm lockfile
│   ├── public/favicon.svg
│   ├── src/
│   │   ├── App.tsx             # Page shell (skip link + main landmark)
│   │   ├── components/ui/
│   │   │   ├── demo.tsx        # DemoOne wrapper rendering PrismaHero
│   │   │   ├── prisma-hero.tsx # Pocket-RAG hero component + word animations
│   │   │   └── prisma-hero.test.tsx
│   │   ├── lib/utils.ts        # cn() helper for shadcn components
│   │   ├── test/setup.ts       # Vitest/jsdom setup
│   │   ├── index.css           # Tailwind v4, fonts, design tokens, hero scrim/noise
│   │   └── main.tsx
│   ├── tsconfig*.json
│   └── vite.config.ts          # React + Tailwind plugins, @ alias, Vitest config
├── scripts/
│   └── validate_schemas.py     # Auto-detecting JSON/YAML/OpenAPI/JSON Schema/Pydantic validator
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Git**
- **Python 3.13** recommended (pinned dependencies require Python ≥ 3.11; CI uses 3.13)
- **Node.js 24** with **npm 11** (frontend; CI uses Node 24 and `npm ci`)
- No database server or credentials are required for the default local setup (ChromaDB,
  SQLite and local files). `GROQ_API_KEY` is needed only for grounded LLM answers via
  `/api/v1/chat`. Supabase/pgvector is optional.

---

## Local Setup

### 1. Create a virtual environment

```bash
git clone https://github.com/OSPC-VITC/Pocket-RAG.git
cd Pocket-RAG
python -m venv .venv
```

Activate it:

```bash
# Windows (Git Bash)
source .venv/Scripts/activate
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

### 2. Install backend dependencies

Runtime only:

```bash
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

For development (tests, linters, type-checking, schema validators):

```bash
python -m pip install -r backend/requirements-dev.txt
```

### 3. Configure environment variables

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

`.gitignore` ignores `.env` and `.env.*` everywhere while keeping `.env.example` edited.
Edit `backend/.env` for local values; never commit real secrets. Full variable reference:
[`backend/CONFIGURATION.md`](backend/CONFIGURATION.md).

Common backend variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `Pocket-RAG` | Service name |
| `APP_ENV` | `development` | `development`/`testing`/`staging`/`production` |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_JSON` | `false` | Emit structured JSON logs |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed frontend origins |
| `GROQ_API_KEY` | _(empty)_ | Groq key; only needed for answer generation |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq chat model |
| `VECTOR_STORE_PROVIDER` | `chroma` | `chroma` or `pgvector` |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model |
| `EMBEDDING_DIMENSION` | `384` | Must match the embedding model |
| `RERANKER_ENABLED` | `true` | Enable CrossEncoder reranking |
| `EVALUATION_DATASET_PATH` | `./evaluation/datasets/evaluation_dataset.json` | Default evaluation dataset |
| `SUPABASE_DB_HOST`, `_PORT`, `_NAME`, `_USER`, `_PASSWORD` | _(empty)_ / `5432` / `postgres` | Required only for `pgvector` |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Frontend backend base URL |

### 4. Run the backend

From `backend/` with the root virtualenv activated:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API base: `http://localhost:8000`, Swagger UI at `/docs`, health at `/health`.
- First ingestion/retrieval downloads embedding/reranker models from Hugging Face.
- For pgvector, run `backend/migrations/pgvector/001_enable_pgvector.sql` in Supabase
  first and set the `SUPABASE_DB_*` variables.

Quick smoke check:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/api/v1/ingest -F "file=@some-document.txt"
curl -X POST http://localhost:8000/api/v1/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"your question","mode":"hybrid"}'
```

See [`backend/API.md`](backend/API.md) for `/chat`, `/evaluate`, batch ingestion and
document management.

### 5. Frontend setup

```bash
cd frontend
npm ci
npm run dev       # http://localhost:5173
```

Typical local services: frontend on `http://localhost:5173`, backend on
`http://localhost:8000`.

#### shadcn/ui component structure

The frontend follows the shadcn/ui layout: `components.json` points the UI alias at
`@/components/ui` → `frontend/src/components/ui`, with `cn()` in `frontend/src/lib/utils.ts`
and design tokens in `frontend/src/index.css`. The Pocket-RAG hero is owned in
`frontend/src/components/ui/prisma-hero.tsx` and rendered by `src/components/ui/demo.tsx`.

To add more shadcn components (from `frontend/`):

```bash
npx shadcn@latest add button
```

New components land in `frontend/src/components/ui/` and use the project's Tailwind v4 +
CSS-variable theme.

---

## Running Tests and CI Checks

With the root virtualenv activated.

**Backend** (from `backend/`):

```bash
ruff check .
mypy .
python -m pytest -q
```

The default test suite is offline and uses deterministic fakes plus isolated temporary
paths; no Groq key or network access is required. Opt-in real-service tests:

```bash
RUN_MODEL_TESTS=1 python -m pytest -q -m requires_model tests/test_real_models.py
RUN_POSTGRES_TESTS=1 python -m pytest -q -m requires_postgres tests/test_real_models.py
```

**Schema validation** (from repository root):

```bash
python scripts/validate_schemas.py
```

**Frontend** (from `frontend/`):

```bash
npm run lint                 # oxlint
npm run typecheck            # tsc -p tsconfig.app.json --noEmit
npm test                     # vitest run
npm run build                # tsc -b && vite build
```

### GitHub Actions CI

`.github/workflows/ci.yml` triggers on `push` and `pull_request` to `main` and runs three
independent jobs:

| Job | What it does |
| --- | --- |
| **Frontend CI** | Sets up Node 24 with npm cache, runs `npm ci`, then `lint` (oxlint), `typecheck` (`tsc --noEmit`), `CI=true npm test` (Vitest) and `npm run build` (Vite production bundle). |
| **Backend CI** | Sets up Python 3.13, installs `backend/requirements-dev.txt`, runs `ruff check .`, `mypy .` (only if a mypy config exists), and `pytest -q` when tests exist. Tests use fakes and require no secrets/network. |
| **Schema Validation** | Installs `backend/requirements-dev.txt` and runs `python scripts/validate_schemas.py`: parses all JSON/YAML, validates OpenAPI documents with `openapi-spec-validator`, checks JSON Schema definitions with `jsonschema`, imports Pydantic models and generates JSON Schema, and checks Alembic migrations if present. Also type-checks the frontend when `frontend/package.json` + `frontend/tsconfig.json` exist. |

All jobs have read-only repository permissions and cancel superseded runs on the same ref.

---

## Dependency Management

- **Python:** exact pins in `backend/requirements.txt` (runtime) and
  `backend/requirements-dev.txt` (dev tools; includes `-r requirements.txt`). To update,
  change the pin and verify with:
  `python -m pip install -r backend/requirements-dev.txt` and the checks above.
- **Frontend:** dependencies are declared in `frontend/package.json` and locked in
  `frontend/package-lock.json`; use `npm ci` for deterministic installs.
- **Dependabot** (`.github/dependabot.yml`) opens grouped weekly PRs for:
  - `pip` in `/backend`
  - `npm` in `/frontend`
  - `github-actions` in `/`

Frontend package manager is npm. If the frontend switches to pnpm or yarn, update the
frontend CI install commands, the Dependabot ecosystem config, and commit the corresponding
lockfile.

---

## Deployment Notes

- No deployment workflow, container image or hosting config is present in this repository
  yet; CI only builds, validates and tests.
- The frontend builds to static files in `frontend/dist/` (`npm run build`, ready for any
  static host or CDN). The hero references an external CloudFront MP4 on desktop and an
  Unsplash still on mobile/reduced-motion — ensure those hosts are reachable or self-host
  the assets before shipping to a restricted network.
- When adding deployment, keep secrets in GitHub Actions secrets or the platform secret
  store, never in `.env` files, workflow YAML or images.
- For production: set `APP_ENV=production`, a strong `SECRET_KEY`, explicit
  `CORS_ORIGINS`, and `GROQ_API_KEY`; consider `VECTOR_STORE_PROVIDER=pgvector` for
  shared vector storage. SQLite metadata, local files, BM25 JSON and Chroma persistence
  are intended for local/single-instance deployments unless placed on shared durable storage.
- Rate limiting is in-memory and single-process; use a gateway/WAF for multi-replica
  deployments. The backend API has no authentication yet — add an auth layer before
  exposing uploads/chat publicly.
- Build artifacts (`dist/`, `build/`, `.vite/`, `.next/`, etc.), local databases,
  `data/` and vector-store directories (`chroma_data/`) are git-ignored and should be
  generated at build/runtime.

---

## Security Considerations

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

---

## Contribution Guidelines

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for development environment setup, branching
strategy, commit conventions and pull request workflow.

---

## License

This project is licensed under the MIT License - see the [LICENSE] file for details.