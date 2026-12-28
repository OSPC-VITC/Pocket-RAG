# Pocket-RAG

Pocket-RAG is a lightweight retrieval-augmented generation (RAG) project organized as a
Python backend and a TypeScript frontend. This repository currently contains the project
bootstrap essentials: dependency manifests, CI/CD, Dependabot and schema-validation tooling.

> **Current status:** no application source code (`backend/app`, `frontend/package.json`,
> etc.) has been committed yet. CI jobs auto-detect their workspaces and skip cleanly until
> the matching manifests exist. The backend requirements and environment templates below
> are the pinned baseline stack for the code that will be added.

## Key features

- **Three-job GitHub Actions CI** (`Frontend CI`, `Backend CI`, `Schema Validation`) on
  pushes and pull requests to `main`.
- **Auto-detecting schema validation** for JSON/YAML syntax, OpenAPI documents, JSON Schema
  files, Alembic migrations and Pydantic models, plus TypeScript type-checking when a
  frontend `tsconfig.json` exists.
- **Pinned backend dependencies** with runtime and development sets split across
  `backend/requirements.txt` and `backend/requirements-dev.txt`.
- **Weekly Dependabot updates** for Python (`pip`), frontend (`npm`) and GitHub Actions.
- **Safe-by-default git hygiene** covering env files, virtualenvs, caches, build output,
  local databases, data folders and generated vector indexes.

## Tech stack & architecture

| Layer | Stack / tooling | Notes |
| --- | --- | --- |
| Backend runtime | Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings | Pinned in `backend/requirements.txt` |
| Persistence | SQLAlchemy, Alembic, SQLite via `DATABASE_URL` | Baseline dependencies; no models/migrations yet |
| Uploads | python-multipart | For multipart/file uploads once endpoints exist |
| Backend dev tools | pytest, pytest-asyncio, httpx, ruff, mypy | Pinned in `backend/requirements-dev.txt` |
| Frontend | Node.js 24, npm 11, TypeScript (Vite-friendly scripts) | `frontend/package.json` not present yet; CI expects `frontend/` and npm |
| Schema validation | `scripts/validate_schemas.py`, jsonschema, openapi-spec-validator, PyYAML, `tsc --noEmit` | Auto-skips missing artifacts |
| CI/CD & deps | GitHub Actions, Dependabot | `.github/workflows/ci.yml`, `.github/dependabot.yml` |

### Intended application architecture

```text
frontend/ (React/Vite/TS app - to be added)
   │  HTTP (VITE_API_BASE_URL)
   ▼
backend/ (FastAPI service - to be added)
   ├── REST API + Pydantic request/response schemas
   ├── document ingestion, chunking and retrieval pipeline
   └── persistence in ./data (SQLite + local vector index, git-ignored)
```

The current repository implements the tooling around this architecture; the application
directories and source modules are placeholders to be filled in.

## Repository structure

```text
Pocket-RAG/
├── .github/
│   ├── dependabot.yml          # Weekly pip, npm and github-actions updates
│   └── workflows/
│       └── ci.yml              # Frontend CI, Backend CI, Schema Validation
├── backend/
│   ├── .env.example            # Starter backend environment variables
│   ├── requirements.txt        # Pinned runtime dependencies
│   └── requirements-dev.txt    # Dev/test/schema-validation tools (-r requirements.txt)
├── frontend/
│   └── .env.example            # Starter frontend environment variables
├── scripts/
│   └── validate_schemas.py     # Auto-detecting schema/OpenAPI/Alembic/Pydantic validator
├── .gitignore
└── README.md
```

Expected paths once the app is added (used by CI/Dependabot):

- Python backend at `backend/` with `requirements.txt`, tests as `backend/tests/test_*.py`,
  and optional `backend/pyproject.toml`/`mypy.ini`.
- `frontend/package.json` plus `frontend/package-lock.json` (npm) with `lint`, `typecheck`
  (or `type-check`), `test` and `build` scripts.
- Database migrations at `backend/alembic.ini` + `backend/alembic/versions/*.py`.
- OpenAPI specs (`openapi.yaml`, `openapi.json`, ...) or JSON Schema files
  (`*.schema.json`, `*.schema.yaml`, `*.schema.yml`) anywhere outside ignored build dirs.

## Prerequisites

- **Git**
- **Python 3.13** recommended (all pinned dependencies require Python ≥ 3.11; CI uses 3.13).
- **Node.js 24** with **npm 11** (for the frontend once `frontend/package.json` exists).
- No database server is required for local development by default (SQLite is assumed).

## Local setup

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/OSPC-VITC/Pocket-RAG.git
cd Pocket-RAG
python -m venv backend/.venv
```

Activate it:

```bash
# Windows (Git Bash / PowerShell: .\backend\.venv\Scripts\Activate.ps1)
source backend/.venv/Scripts/activate

# macOS / Linux
source backend/.venv/bin/activate
```

### 2. Install backend dependencies

Runtime only:

```bash
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

For development (includes runtime dependencies, tests, linters and schema validators):

```bash
python -m pip install -r backend/requirements-dev.txt
```

### 3. Configure environment variables

Copy the templates and fill in local values (real secrets must never be committed):

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

`.gitignore` ignores `.env` and `.env.*` everywhere while keeping `.env.example` tracked.

> The templates are a starting contract. When backend code is added, ensure its
> `pydantic-settings` field names/aliases match `backend/.env` (or rename the template keys).

| Variable | Scope | Default | Purpose |
| --- | --- | --- | --- |
| `APP_NAME` | backend | `Pocket-RAG` | Service name |
| `APP_ENV` | backend | `development` | Runtime environment |
| `APP_HOST` | backend | `127.0.0.1` | Uvicorn bind host |
| `APP_PORT` | backend | `8000` | Uvicorn bind port |
| `LOG_LEVEL` | backend | `INFO` | Logging level |
| `CORS_ORIGINS` | backend | `http://localhost:5173` | Comma-separated allowed frontend origins |
| `OPENAI_API_KEY` | backend | _(empty)_ | Hosted LLM/embedding provider key (optional) |
| `OLLAMA_BASE_URL` | backend | `http://localhost:11434` | Local OpenAI-compatible endpoint (optional) |
| `DATABASE_URL` | backend | `sqlite:///./data/pocket_rag.db` | SQLAlchemy connection string |
| `DATA_DIR` | backend | `./data` | Local document/vector storage directory (git-ignored) |
| `VITE_API_BASE_URL` | frontend | `http://localhost:8000` | Backend base URL exposed to the browser |

### 4. Frontend setup

No frontend package exists yet. Once `frontend/package.json` is added:

```bash
cd frontend
npm ci            # use this once frontend/package-lock.json is committed
# or: npm install
npm run dev
```

Typical local services: frontend on `http://localhost:5173`, backend on
`http://localhost:8000`.

## Running tests and CI checks

Run these from the repository root with the backend virtualenv activated.

**Backend**

```bash
cd backend
ruff check .                 # lint (runs in CI whenever Python sources exist)
mypy .                       # type-check (runs in CI when a mypy config exists)
python -m pytest -q          # tests (runs in CI when test_*.py / *_test.py exist)
```

**Schema validation**

```bash
python scripts/validate_schemas.py
```

**Frontend** (once `frontend/package.json` exists)

```bash
cd frontend
npm run lint
npm run typecheck            # or: npm run type-check / npx tsc --noEmit
CI=true npm test
npm run build
```

### GitHub Actions CI

`.github/workflows/ci.yml` triggers on `push` and `pull_request` to `main` and runs three
independent jobs:

| Job | What it does |
| --- | --- |
| **Frontend CI** | Requires `frontend/package.json`; sets up Node 24, runs `npm ci` (or `npm install` if no lockfile), then `lint`, `typecheck`/`type-check`/`tsc --noEmit`, `CI=true npm test`, and `build` for whichever scripts exist. Without `frontend/package.json` it logs a notice and passes. |
| **Backend CI** | Sets up Python 3.13 from `backend/requirements.txt`, installs runtime + `requirements-dev.txt`, runs `ruff check .`, `mypy .` (only if a mypy config exists), and `pytest -q` when tests exist. |
| **Schema Validation** | Installs `backend/requirements-dev.txt` and runs `python scripts/validate_schemas.py`: parses all JSON/YAML, validates OpenAPI documents with `openapi-spec-validator`, checks JSON Schema definitions with `jsonschema`, imports Pydantic models and generates JSON Schema, and verifies Alembic migrations have a single head. If `frontend/package.json` + `frontend/tsconfig.json` exist, it also installs frontend deps and runs the typecheck/`tsc --noEmit` to validate TypeScript schema definitions. |

All jobs have read-only repository permissions and cancel superseded runs on the same ref.
Currently, with no application files, Frontend CI and Schema Validation skip cleanly while
Backend CI verifies the pinned dependencies install.

## Dependency management

- **Python:** exact pins in `backend/requirements.txt` (runtime) and
  `backend/requirements-dev.txt` (dev tools; includes `-r requirements.txt`). To update,
  change the pin and verify with:
  `python -m pip install -r backend/requirements-dev.txt` and the checks above.
- **Frontend:** use `npm install`/`npm ci`; commit `frontend/package-lock.json` so CI and
  Dependabot use deterministic installs.
- **Dependabot** (`.github/dependabot.yml`) opens grouped weekly PRs for:
  - `pip` in `/backend`
  - `npm` in `/frontend` (activates once a `package.json`/lockfile exists there)
  - `github-actions` in `/`

Assumption: npm is the frontend package manager. If the frontend switches to pnpm or yarn,
update the frontend CI install commands, the Dependabot ecosystem directory/config, and
commit the corresponding lockfile.

## Deployment notes

- No deployment workflow, container image or hosting config is present in this repository
  yet; CI only validates code and schemas.
- When adding deployment, keep secrets in GitHub Actions secrets or the platform secret
  store, never in `.env` files, workflow YAML or images.
- Build artifacts (`dist/`, `build/`, `.vite/`, `.next/`, etc.), local databases and
  `data/`/vector-store directories are git-ignored and should be generated at build/runtime.
- For production, override `APP_ENV`, `CORS_ORIGINS`, `DATABASE_URL` and data paths via
  environment variables; SQLite in `./data` is intended for local/single-instance use only.
