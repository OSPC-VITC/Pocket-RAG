# CHANGELOG.md - Project Change Log

All notable changes to this project will be documented in this file.
Following the **Keep a Changelog** conventions.

## [Unreleased]

### Added
- **feat(backend): add intent-aware guardrails for conversation and document queries** (`ae66304`)
  - Input guard, keyword guard, system guard, context guard, and output guard layers
  - Intent classifier routing `basic_conversation` vs `document_query`
  - Out-of-scope refusal with `400 guardrail_blocked` and `details.guardrail` /
    `details.reason`
  - Mixed greeting + unrelated refusal with brief greeting preserved
  - Conversation turns return `citations=[]`, `sources=[]`, `grounded=false`,
    `insufficient_context=false`, `metadata.intent`, no retrieval metadata
  - Document queries add `metadata.intent`; full RAG pipeline retained
- **feat(frontend): simplify landing and workspace, refine glass opacity** (`1b293f9`)
  - Landing page: hero + Get Started only; removed overview/tech-stack/features/footer
  - Removed Architecture page/tab and route from workspace
  - Removed duplicate library-style composer button linking to Documents
  - Glass opacity refined: main panel `rgb(10 13 12 / 0.45)` (from `0.53`), sidebar,
    composer (~5-10 percentage points lower, blur/ borders/ shadows/ radius/ typography
    preserved)
  - `ChatProvider` guardrail error message cleanup: displayed without reason suffix
  - `SuggestionChips.tsx` retained (document-filename-based suggestions, not Architecture)
- **fix(ci): parse JSONC tsconfig files in schema validation** (`ff1e200`)
  - `scripts/validate_schemas.py` now strips JSONC comments/trailing commas from
    `tsconfig*.json` before parsing; resolves Schema Validation CI failure
- **feat(frontend): redesign workspace as glass shell over landing backdrop** (`f51b65a`)
  - Workspace glass panel with refined opacity
  - Architecture UI removed from workspace
- **feat(frontend): connect landing Get Started to workspace and trim hero nav** (`a3a0e60`)
  - Landing Get Started CTA wired to workspace navigation
  - Hero nav trimmed

### Changed
- **Refactored guardrail architecture**: modular `IntentGuard` added; `InputGuard`,
  `KeywordGuard`, and output guard remain independent layers
- **CONVERSATION_PROMPT_VERSION="1.0.0"** set; existing `PROMPT_VERSION="1.0.0"`
  preserved for compatibility
- **RAG pipeline metadata**: `metadata.retrieval=null`, `metadata.context=null` for
  conversation turns; `metadata.intent` added for document queries
- **Glass opacity values** refined across main panel, sidebar, and composer while
  preserving blur, borders, shadows, radius, typography, and readable text

### Fixed
- **Schema Validation CI**: `scripts/validate_schemas.py` JSONC tsconfig parsing fix
  (commit `ff1e200`); resolves `frontend/tsconfig.app.json` and
  `frontend/tsconfig.node.json` parse failures in CI

## [0.2.0] - 2026-12-29

### Added
- Initial release of Pocket-RAG with core RAG functionality
- Backend: document ingestion, hybrid retrieval (semantic + BM25 via RRF),
  CrossEncoder reranking, guardrails, Groq LLM generation, evaluation metrics
- Frontend: landing hero, chat interface, document management pages
- CI: Frontend CI, Backend CI, Schema Validation GitHub Actions workflows
- Dependabot: weekly updates for Python, npm, and GitHub Actions
- Backend documentation: `backend/README.md`, `backend/ARCHITECTURE.md`,
  `backend/API.md`, `backend/CONFIGURATION.md`, `backend/DECISIONS.md`,
  `backend/TODO.md`
- Frontend documentation: `frontend/src/index.css` (design tokens, glass opacity),
  `frontend/package.json`, `frontend/vite.config.ts`

### Changed
- Pinned dependency versions in `backend/requirements.txt` and
  `backend/requirements-dev.txt`
- Frontend: React 19, Vite 8, TypeScript 7, Tailwind CSS v4, shadcn/ui radix-nova
- Backend: Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings
- Schema validation script: `scripts/validate_schemas.py` initial version

## [0.1.0] - 2025-01-01

### Added
- Project bootstrap: repository structure, CI workflows, Dependabot configuration
- Initial backend skeleton: FastAPI app, config, logging, security middleware
- Initial frontend scaffold: Vite + React + TypeScript + Tailwind v4
