# CONTRIBUTING.md - Contributor Guidelines

## Repository Setup

### Prerequisites

- **Git** (https://git-scm.com/)
- **Python 3.13** (pinned dependencies require Python ≥ 3.11; CI uses 3.13)
- **Node.js 24** with **npm 11** (frontend; CI uses Node 24 and `npm ci`)
- No database server or credentials are required for the default local setup

### Getting Started

1. **Fork the repository** on GitHub and clone your fork:
   ```bash
   git clone https://github.com/OSPC-VITC/Pocket-RAG.git
   cd Pocket-RAG
   ```

2. **Create a virtual environment** and install dependencies:
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -r backend/requirements.txt
   python -m pip install -r backend/requirements-dev.txt
   cd frontend && npm ci && cd ..
   ```

3. **Configure environment variables** (copy templates, never commit real secrets):
   ```bash
   cp backend/.env.example backend/.env
   cp frontend/.env.example frontend/.env
   # Edit backend/.env with local values only
   ```

4. **Verify the setup** runs the checks:
   ```bash
   # Backend
   ruff check .
   mypy .
   python -m pytest -q

   # Frontend
   npm run lint
   npm run typecheck
   npm test

   # Schema validation
   python scripts/validate_schemas.py
   ```

### Directory Layout

```
Pocket-RAG/
├── backend/          # FastAPI application (see backend/README.md for details)
│   ├── app/          # all Python modules
│   ├── tests/        # pytest suite
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/         # React + Vite + TypeScript + Tailwind + shadcn/ui
│   ├── package.json
│   ├── vite.config.ts
│   └── src/          # components, contexts, hooks, lib, pages, services
├── .github/          # CI, dependabot, templates and instructions
│   ├── workflows/
│   └── dependabot.yml
├── scripts/          # validate_schemas.py
└── README.md
```

## Development Environment

### Backend

- Run the backend: `uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload` from `backend/`
- API base: `http://localhost:8000`; Swagger UI at `/docs`; health at `/health`
- First ingestion/retrieval downloads embedding/reranker models from Hugging Face
- For pgvector: run `backend/migrations/pgvector/001_enable_pgvector.sql` in Supabase first

### Frontend

- Run the frontend: `npm run dev` from `frontend/` (http://localhost:5173)
- Proxy the backend by setting `VITE_API_BASE_URL=http://localhost:8000` (default)
- shadcn/ui components: `npx shadcn@latest add <name>` from `frontend/`

### CI Checks (run before committing)

```bash
# Backend (from repository root, virtualenv activated)
ruff check .
mypy .
python -m pytest -q
python scripts/validate_schemas.py

# Frontend (from frontend/)
npm run lint
npm run typecheck
npm test
npm run build
```

## Branching Strategy

- **Work on a feature branch** off `main`: `git checkout -b feat/<short-description>` or
  `git checkout -b fix/<short-description>`
- **Keep branches focused** on a single logical change
- **Squash-merge** into `main` on PR (not rebase-merge, to preserve PR discussion)
- **Do not commit directly to `main`**; all changes go through PR review
- Delete the feature branch after the PR is merged

## Commit Conventions

Use **conventional commits** format: `type(scope): description`

| Type | Description |
| --- | --- |
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation change |
| `style` | Formatting, semi-colons, missing colon, etc. (no code change) |
| `refactor` | Code restructuring that does not change behavior |
| `test` | Adding missing tests or fixing tests |
| `chore` | Routine maintenance, bumping dependencies |

**Examples:**
- `feat(backend): add intent-aware guardrails for conversation and document queries`
- `fix(frontend): refine glass opacity for main panel and composer`
- `chore(ci): update Dependabot schedule to weekly`
- `docs(readme): add Troubleshooting section`

## Pull Request Workflow

1. **Push** your feature branch to your fork on GitHub
2. **Open a PR** against `OSPC-VITC/Pocket-RAG:main` via the GitHub UI
3. **Fill the PR template** (see `.github/PULL_REQUEST_TEMPLATE.md`)
4. **Ensure all CI checks pass**:
   - `Backend CI` — `ruff check`, `mypy`, `pytest -q`
   - `Frontend CI` — `oxlint`, `tsc --noEmit`, `vitest run`, `vite build`
   - `Schema Validation` — `python scripts/validate_schemas.py`
5. **Address reviewer feedback** with new commits on the same branch (push automatically
   updates the PR)
6. **After approval**, the maintainer will squash-merge into `main`
7. **Delete the feature branch**

**PR Template requirements:**
- Clear title following `type(scope): description` convention
- Summary of changes (what, why, how)
- Related issue references (e.g. `Closes #123` or `See issue #123`)
- Testing evidence: which checks were run and their results
- Screenshots if UI changes affect layout/visual appearance
- Breaking-change disclosure (if applicable)
- Documentation update requirements (if applicable)

## Coding Standards

### Python

- Format with **ruff**: `ruff check .` and `ruff format .`
- Type-check with **mypy**: `mypy .`
- Use type annotations on function signatures; avoid `Any` where possible
- Docstrings follow numpy style where used; many modules use inline comments only
- Never `print()` in production code; use structured logging from
  `app.observability.logging`
- Guardrails are independent layers; do not replace one with another
- New environment variables: add to `backend/.env.example` and `backend/CONFIGURATION.md`;
  never commit real secrets
- Pydantic v2 model JSON Schema is generated by `scripts/validate_schemas.py`

### TypeScript / Frontend

- Format with **oxlint**: `npm run lint`; fix errors only, do not suppress with `# noqa`
- Type-check with **tsc**: `npm run typecheck` (`tsc -p tsconfig.app.json --noEmit`)
- Test with **vitest**: `npm test` (`vitest run`)
- Components use **shadcn/ui** patterns: `cn()` helper from
  `frontend/src/lib/utils.ts`, Radix Nova primitives, Tailwind v4 utility-first
- Design tokens in `frontend/src/index.css`; refer via `var(--token-name)` never hardcoded
- Use **lucide-react** icons; `aria-hidden` or `aria-label` on decorative icons
- Tailwind v4: `@import "tailwindcss"` + `@tailwindcss/vite` in `vite.config.ts`; no
  `tailwind.config.js` — all tokens are CSS variables
- New `.tsx` components: copy from `frontend/src/components/ui/` and edit; do not create
  parallel component libraries

## Testing Before Submission

**Always run** these checks before opening a PR:

```bash
# Backend
cd backend
ruff check .
mypy .
python -m pytest -q
python scripts/validate_schemas.py

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

If any check fails, fix the issue on the feature branch before pushing.

**Do not commit** lint/typecheck errors. Pre-existing warnings are documented in the
repository and should not be introduced by new changes.

## Documentation Updates

- If adding, removing, or renaming environment variables, update:
  - `backend/.env.example` (placeholders only)
  - `backend/CONFIGURATION.md` (full variable reference)
  - Any code that references the variable
  - CI workflows if they inject the variable
- If adding a new API endpoint, update `backend/API.md`
- If changing file structure or module locations, update `AGENTS.md` repository structure
  section and ensure all imports are updated
- Bug reports and feature requests should include relevant test coverage

## Bug Reporting

1. Search the existing [GitHub Issues](https://github.com/OSPC-VITC/Pocket-RAG/issues)
   to avoid duplicates
2. Open a new issue with the template label
3. Include:
   - Clear description of the bug
   - Steps to reproduce
   - Expected behavior
   - Actual behavior
   - Backend/Python version (`python --version`)
   - Frontend/Node version (`node --version` + `npm --version`)
   - Operating system and browser (if frontend-related)
   - Relevant `.env` values (obfuscated, e.g. `GROQ_API_KEY=***`)
   - Output of `python scripts/validate_schemas.py` if config-related

## Feature Contributions

1. Follow the **conventional commits** format
2. Include appropriate tests (unit or integration) for new functionality
3. Run the full test suite (`python -m pytest -q`) before submitting
4. Ensure frontend checks pass (`npm run lint && npm run typecheck && npm run build`)
5. Update documentation if the feature changes an API, env var, or architectural decision
6. Reference any relevant ADRs in `backend/DECISIONS.md` or design notes

## Pull Request Checklist

- [ ] Code follows the project's Python/TypeScript conventions
- [ ] `ruff check .` passes (backend) / `npm run lint` passes (frontend)
- [ ] `mypy .` passes (backend) / `npm run typecheck` passes (frontend)
- [ ] `python -m pytest -q` passes (backend) / `npm test` passes (frontend)
- [ ] `python scripts/validate_schemas.py` passes (schema validation)
- [ ] No `.env` files or real secrets are committed
- [ ] PR title follows conventional commits format
- [ ] PR description includes summary, related issues, and testing evidence
- [ ] No unrelated refactoring (keep changes focused and single-purpose)
- [ ] Documentation is updated if API, env vars, or architecture changes

## Existing Directories and Files to Preserve

- `.gitignore` — do not remove entries for `.env`, `data/`, `chroma/`, `vectorstore/`,
  `uploads/`, `.venv/`, `node_modules/`, etc.
- `backend/pyproject.toml` — ruff, mypy and pytest configuration
- `backend/requirements.txt` and `backend/requirements-dev.txt` — pinned dependencies
- `frontend/package.json` and `frontend/package-lock.json` — npm dependencies and lockfile
- `frontend/vite.config.ts` — React + Tailwind plugins, `@` alias, Vitest config
- `scripts/validate_schemas.py` — schema validation script (the JSONC tsconfig fix
  contributed by this project should be preserved)
- `.github/workflows/ci.yml` — CI workflow (do not change permissions or job structure)
- `.github/dependabot.yml` — Dependabot update config
- `backend/ARCHITECTURE.md`, `backend/DECISIONS.md`, `backend/TODO.md`, `backend/API.md`,
  `backend/CONFIGURATION.md` — existing backend documentation
- `frontend/src/index.css` — design tokens and glass opacity values (refined values
  should preserve blur, borders, shadows, radius, typography and readable text)
