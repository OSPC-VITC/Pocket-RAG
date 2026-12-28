# Pocket-RAG

Pocket-RAG is a lightweight retrieval-augmented generation (RAG) project organized as a
Python backend and a TypeScript frontend. The repository includes the project bootstrap
(dependency manifests, CI/CD, Dependabot, schema validation) and the frontend landing page
with a cinematic Pocket-RAG hero component.

> **Current status:** the frontend app is scaffolded under `frontend/` (React + Vite +
> TypeScript + Tailwind CSS v4 + shadcn/ui). The backend source (`backend/app`, models,
> migrations, API routes) has not been committed yet; `backend/requirements.txt` is the
> pinned baseline stack for it, and Backend CI skips source checks cleanly until Python files
> exist.

## Key features

- **Pocket-RAG landing hero** (`frontend/src/components/ui/prisma-hero.tsx`): full-viewport
  video/photo backdrop, animated serif wordmark, responsive layout, keyboard-accessible
  navigation and CTA, reduced-motion support and mobile-friendly poster image.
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
| Frontend | React 19, Vite 8, TypeScript 7, Tailwind CSS v4 (`@tailwindcss/vite`), shadcn/ui (`radix-nova`), framer-motion, lucide-react | `frontend/`, npm 11, Node.js 24 |
| Frontend fonts | Geist Variable (UI/body), Instrument Serif (display) | Self-hosted via `@fontsource` packages |
| Frontend tooling | oxlint, Vitest 5, Testing Library, jsdom | `npm run lint`, `typecheck`, `test`, `build` |
| Schema validation | `scripts/validate_schemas.py`, jsonschema, openapi-spec-validator, PyYAML, `tsc --noEmit` | Auto-skips missing artifacts |
| CI/CD & deps | GitHub Actions, Dependabot | `.github/workflows/ci.yml`, `.github/dependabot.yml` |

### Application architecture

```text
frontend/ (React + Vite + TypeScript + Tailwind + shadcn/ui)
   │  landing hero at /, HTTP via VITE_API_BASE_URL
   ▼
backend/ (FastAPI service - to be added)
   ├── REST API + Pydantic request/response schemas
   ├── document ingestion, chunking and retrieval pipeline
   └── persistence in ./data (SQLite + local vector index, git-ignored)
```

The frontend landing page is implemented; the backend application modules are still to be
added. CI, Dependabot and schema validation are already wired for both sides.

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
│   └── validate_schemas.py     # Auto-detecting schema/OpenAPI/Alembic/Pydantic validator
├── .gitignore
└── README.md
```

Expected paths once the backend app is added (used by CI/Dependabot):

- Python backend at `backend/` with `requirements.txt`, tests as `backend/tests/test_*.py`,
  and optional `backend/pyproject.toml`/`mypy.ini`.
- Database migrations at `backend/alembic.ini` + `backend/alembic/versions/*.py`.
- OpenAPI specs (`openapi.yaml`, `openapi.json`, ...) or JSON Schema files
  (`*.schema.json`, `*.schema.yaml`, `*.schema.yml`) anywhere outside ignored build dirs.

## Prerequisites

- **Git**
- **Python 3.13** recommended (all pinned dependencies require Python ≥ 3.11; CI uses 3.13).
- **Node.js 24** with **npm 11** (frontend; CI uses Node 24 and `npm ci`).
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

**Frontend**

```bash
cd frontend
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
| **Backend CI** | Sets up Python 3.13 from `backend/requirements.txt`, installs runtime + `requirements-dev.txt`, runs `ruff check .`, `mypy .` (only if a mypy config exists), and `pytest -q` when tests exist. |
| **Schema Validation** | Installs `backend/requirements-dev.txt` and runs `python scripts/validate_schemas.py`: parses all JSON/YAML, validates OpenAPI documents with `openapi-spec-validator`, checks JSON Schema definitions with `jsonschema`, imports Pydantic models and generates JSON Schema, and verifies Alembic migrations have a single head. If `frontend/package.json` + `frontend/tsconfig.json` exist, it also installs frontend deps and runs the typecheck/`tsc --noEmit` to validate TypeScript schema definitions. |

All jobs have read-only repository permissions and cancel superseded runs on the same ref.
With the frontend now checked in, Frontend CI and Schema Validation run fully; Backend CI
installs the pinned Python requirements and skips source lint/type/test steps until backend
Python files are added.

## Dependency management

- **Python:** exact pins in `backend/requirements.txt` (runtime) and
  `backend/requirements-dev.txt` (dev tools; includes `-r requirements.txt`). To update,
  change the pin and verify with:
  `python -m pip install -r backend/requirements-dev.txt` and the checks above.
- **Frontend:** dependencies are declared in `frontend/package.json` and locked in
  `frontend/package-lock.json`; use `npm ci` for deterministic installs. Runtime includes
  `framer-motion`, `lucide-react`, Tailwind v4 and shadcn/ui dependencies.
- **Dependabot** (`.github/dependabot.yml`) opens grouped weekly PRs for:
  - `pip` in `/backend`
  - `npm` in `/frontend`
  - `github-actions` in `/`

Frontend package manager is npm. If the frontend switches to pnpm or yarn, update the
frontend CI install commands, the Dependabot ecosystem config, and commit the corresponding
lockfile.

## Deployment notes

- No deployment workflow, container image or hosting config is present in this repository
  yet; CI only builds and validates code and schemas.
- The frontend builds to static files in `frontend/dist/` (`npm run build`, ready for any
  static host or CDN). The hero references an external CloudFront MP4 on desktop and an
  Unsplash still on mobile/reduced-motion — ensure those hosts are reachable or self-host
  the assets before shipping to a restricted network.
- When adding deployment, keep secrets in GitHub Actions secrets or the platform secret
  store, never in `.env` files, workflow YAML or images.
- Build artifacts (`dist/`, `build/`, `.vite/`, `.next/`, etc.), local databases and
  `data/`/vector-store directories are git-ignored and should be generated at build/runtime.
- For production, override `APP_ENV`, `CORS_ORIGINS`, `DATABASE_URL` and data paths via
  environment variables; SQLite in `./data` is intended for local/single-instance use only.
