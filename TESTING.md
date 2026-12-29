# TESTING.md - Testing Strategy

This document describes the actual testing strategy, commands, and test environment
configuration for the Pocket-RAG project. Only test frameworks and commands that
actually exist or are explicitly implemented are documented.

## Backend Testing

### Test Framework

- **pytest** with `pytest-asyncio` for async tests
- Default suite runs **offline** with deterministic fakes; no Groq key, ChromaDB
  network access, or PostgreSQL required
- Opt-in real-service tests gated by markers and environment variables

### Test Commands (from `backend/` with virtualenv activated)

```bash
# Default test suite (offline, no credentials required)
python -m pytest -q

# Default suite with verbose output
python -m pytest -v

# Default suite with coverage (if coverage.py installed)
python -m pytest -q --cov=backend/app

# Run specific test file
python -m pytest -q tests/test_guardrails.py
python -m pytest -q tests/test_pipeline.py
python -m pytest -q tests/test_api.py

# Opt-in real-service tests (require explicit opt-in)
RUN_MODEL_TESTS=1 python -m pytest -q -m requires_model tests/test_real_models.py
RUN_POSTGRES_TESTS=1 python -m pytest -q -m requires_postgres tests/test_real_models.py

# Specific model test with marker
python -m pytest -q -m "not requires_model and not requires_postgres" tests/
```

### Test Markers

| Marker | Meaning | When Applied |
| --- | --- | --- |
| `requires_model` | Requires Sentence Transformers / CrossEncoder / Groq model | Skipped by default; opt-in with `RUN_MODEL_TESTS=1` |
| `requires_postgres` | Requires live PostgreSQL/pgvector | Skipped by default; opt-in with `RUN_POSTGRES_TESTS=1` |
| `integration` | Integration/HTTP test with TestClient | Included in default suite |
| `unit` | Unit test with fake/mock implementations | Included in default suite |

### Test File Organization

```
backend/tests/
├── test_guardrails.py    # Input guard, keyword guard, system guard, context guard,
                         # output guard tests
├── test_pipeline.py      # Pipeline tests with deterministic fakes
                         # covering all formats, rollback, reindex/delete, RAG behavior
├── test_api.py           # HTTP integration tests with TestClient
                         # covering every endpoint, envelopes, headers, rate limiting,
                         # CORS/HSTS, OpenAPI paths, log redaction, Chroma persistence
├── test_bm25_retrieval.py # BM25 persistence and retrieval tests
├── test_config.py        # Config tests
├── test_embeddings.py    # Embedding service tests
├── test_groq_provider.py # Groq provider tests (faked/offline by default)
├── test_evaluation.py    # Evaluation service tests
├── test_loaders.py       # Document loader tests (PDF, DOCX, TXT, MD, CSV, XLSX)
├── test_metrics.py       # Metrics and logging tests
├── test_reranking.py    # CrossEncoder reranking tests (faked)
├── test_validation.py    # Input validation tests
├── test_vector_store.py  # Vector store interface tests (Chroma fake)
├── test_real_models.py   # Opt-in real-model/Postgres tests (marked requires_model/
                         # requires_postgres, skipped by default)
├── conftest.py           # Shared test fixtures (temp paths, fake embeddings,
                         # fake reranker, fake Chroma client, isolated paths)
└── helpers.py            # Test helpers (document creation, assertion helpers)
```

### Adding Tests

- **Unit tests**: Place in `backend/tests/`, follow existing patterns, use fixtures from
  `conftest.py`. Run `python -m pytest -q` to verify.
- **Integration tests**: Add to `backend/tests/test_api.py` or create new test file;
  use `TestClient` from `httpx` to test endpoints. Run full suite to verify no regressions.
- **Real-model/Postgres tests**: Add markers `@pytest.mark.requires_model` or
  `@pytest.mark.requires_postgres`; gate with environment variable checks. Do not
  commit these as passing by default.

### Test Fixtures (conftest.py key features)

- `temp_dir` — isolated temporary directory per test (no cross-test contamination)
- `fake_embedding_provider` — returns deterministic embeddings; avoids Sentence
  Transformers download
- `fake_cross_encoder` — returns deterministic rerank scores; avoids CrossEncoder
  download
- `fake_chroma_client` — Chroma client with best-effort cleanup (session temp root);
  used when Chroma operations are needed without real models
- `isolated_paths` — ensures BM25 index, Chroma persist dir are per-test and cleaned
  up after
- `sample_document` — creates a minimal in-memory document for loader/chunker tests

## Frontend Testing

### Test Framework

- **Vitest 5** with jsdom environment
- `npm test` → `vitest run`
- `vitest --run --reporter=verbose` for detailed output

### Test Commands (from `frontend/`)

```bash
# Default test suite
npm test          # vitest run

# Verbose test suite
npm test -- --reporter=verbose

# Test with coverage (if vitest coverage plugin installed)
npm run test:coverage  # if configured

# Run tests matching a pattern
vitest run -t "component name"

# Watch mode (development)
npm test:watch     # vitest (not for CI)
```

### Test File Organization

```
frontend/src/
├── test/               # Vitest test files
│   ├── setup.ts        # jsdom setup, global mocks
│   └── components/     # Component-level tests
│       └── prisma-hero.test.tsx
├── components/         # UI components (tested via integration/acceptance)
│   └── ui/             # shadcn/ui components
│       └── prisma-hero.test.tsx (already exists as snapshot/behavior test)
└── main.tsx            # App entry point
```

### Testing Conventions

- Use `describe()` / `it()` or `test()` from Vitest
- Import `render` and `screen` from `@testing-library/react` + `jsdom`
- Prefer `screen.getByRole()`, `screen.getByText()` over queries by selector
- Mock API calls using `vi.mock` or `jest.spyOn` on the API service
- Test behavior, not implementation details
- each test file should have a single describe block describing what is being tested

### Adding Frontend Tests

1. Create `frontend/src/test/<name>.test.tsx` following existing patterns
2. Use `vitest run` to verify the test passes
3. Run `npm run lint && npm run typecheck` to ensure no regressions
4. Do not add tests that require a running backend server; mock the API responses instead

## API Tests

### Backend API Integration Tests

The backend test suite (`backend/tests/test_api.py`) includes `TestClient` tests for
every endpoint:

| Endpoint | Purpose | Verified |
| --- | --- | --- |
| `GET /health` | Liveness check | Status 200, envelope shape |
| `GET /health/ready` | Readiness check | Status 200/503, degraded flag |
| `POST /api/v1/ingest` | Document ingestion | 201 Created, 200 duplicate, validation errors |
| `POST /api/v1/ingest/batch` | Batch ingestion | Total/ingested/duplicates/failed counts |
| `GET /api/v1/documents` | List documents | Pagination, newest first |
| `GET /api/v1/documents/{id}` | Get document | 200/404, DocumentRecord shape |
| `DELETE /api/v1/documents/{id}` | Delete document | 200, deleted counts |
| `POST /api/v1/documents/{id}/reindex` | Re-index document | 200, reindexed status |
| `POST /api/v1/retrieve` | Hybrid retrieval | Results shape, scores, counts, timings |
| `POST /api/v1/chat` | Stateless chat | ChatResult envelope, guardrails |
| `POST /api/v1/evaluate` | Evaluation | EvaluationReport envelope, metrics |
| `GET /api/v1/config` | Service configuration | streaming/session/scope support |

### API Test Coverage

- **Error envelopes**: every error code returns `{"error":{"code","message","request_id","details?"}}`
- **Request IDs**: `X-Request-ID` validated and echoed; invalid/missing → UUID generated
- **Security headers**: CORS, HSTS (production), X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy, Permissions-Policy always present on responses
- **Rate limiting**: 429 with `Retry-After` when exceeded; 0 disables
- **CORS**: configured `CORS_ORIGINS` only; wildcard rejected in production
- **Validation errors**: 422 with `details.errors` as `{loc, msg, type}` list
- **OpenAPI paths**: `/docs`, `/redoc`, `/openapi.json` accessible

### Running API Tests

```bash
cd backend
python -m pytest -q tests/test_api.py
```

### Adding API Tests

1. Add test functions to `backend/tests/test_api.py` following existing patterns
2. Use `from httpx import TestClient;` `client = TestClient(app)`
3. Reference `backend/API.md` for request/response envelope shapes
4. Run `python -m pytest -q tests/test_api.py` to verify
5. Do not modify existing test assertions without reviewing the impact on the full suite

## RAG Pipeline Tests

### Pipeline Test Coverage

`backend/tests/test_pipeline.py` covers:

- **Ingestion**: all document formats (PDF, DOCX, TXT/MD, CSV, XLSX/XLS), preprocessing,
  chunking (recursive + fixed), rollback on failure, reindex, delete
- **Retrieval**: semantic, bm25, hybrid modes; RRF fusion; reranker (fail-open);
  metadata filters; score threshold
- **RAG chat**: input guard, keyword guard, retrieval, context guard (no-context path),
  output guard (citation removal, fallback), ChatResult schema
- **Evaluation**: dataset loading, metric computation (MRR, Precision, Recall, NDCG)
  at configurable k values
- **Guardrails**: input guard matches, keyword guard block/warn/allow, output guard
  fallback and citation removal

### Running Pipeline Tests

```bash
cd backend
python -m pytest -q tests/test_pipeline.py
```

## Guardrail Tests

### Guardrail Test Coverage

`backend/tests/test_guardrails.py` covers:

- **Input guard**: length limits, control characters, prompt-injection heuristics,
  prohibited regex patterns; `400 guardrail_blocked` with `details.guardrail`
  and `details.reason`
- **Keyword guard**: case-insensitive keyword/pattern rules with policy `block`/`warn`/`allow`;
  blocked queries raise `GuardrailViolationError` (400)
- **System guard**: fixed system prompt + untrusted-data delimiters; sanitized document
  text never treated as instructions
- **Context guard**: score threshold (`RETRIEVAL_SCORE_THRESHOLD`), dedupe, token budget
  (`CONTEXT_MAX_TOKENS`); empty survival → deterministic no-context answer,
  `insufficient_context=true`, `grounded=false`, no LLM call
- **Output guard**: JSON schema parsing (`{"answer", "used_sources", "insufficient_context"}`);
  citation removal (only supplied chunks); fallback when no valid citations;
  `grounded` flag validation

### Running Guardrail Tests

```bash
cd backend
python -m pytest -q -k guardrail
# or run the full test file
python -m pytest -q tests/test_guardrails.py
```

## Session Isolation Tests

The backend is stateless; session isolation is managed client-side in browser
`localStorage` (`pocket-rag:sessions:v1` and `pocket-rag:active-session:v1`).

- Each `POST /api/v1/chat` is independent; no conversation history sent or persisted
- `workspace_id` filters documents via metadata; set by the frontend from the active
  session id
- No server-side session endpoints exist; `SESSION_MANAGEMENT_SUPPORTED = false`
  (reported by `/api/v1/config`)

## Test Environment Configuration

### Backend

| Component | Configuration |
| --- | --- |
| **Python virtual environment** | `.venv` at repository root; activate before running any checks |
| **Test temp paths** | Isolated per-test via `conftest.py`; no cross-test contamination |
| **ChromaDB** | Session-based persist directory; best-effort cleanup after tests |
| **Embedding model** | Faked in tests; `fake_embedding_provider` returns deterministic vectors |
| **CrossEncoder** | Faked in tests; `fake_cross_encoder` returns deterministic scores |
| **Groq API** | Not required for default suite; opt-in with `RUN_MODEL_TESTS=1` |
| **PostgreSQL** | Not required for default suite; opt-in with `RUN_POSTGRES_TESTS=1` |
| **Mypy config** | `pyproject.toml`; run `mypy .` to type-check |
| **Ruff config** | `pyproject.toml`; run `ruff check .` to lint |

### Frontend

| Component | Configuration |
| --- | --- |
| **Node version** | 24 (CI); 20+ (local dev) |
| **npm version** | 11 (CI); local version compatible |
| **Environment** | jsdom (Vitest); no browser required |
| **Vite config** | `frontend/vite.config.ts`; includes React, Tailwind, Vitest config |
| **Type check** | `tsc -p tsconfig.app.json --noEmit`; strict mode enabled |
| **Lint** | `oxlint`; configured in `package.json` scripts |
| **Test setup** | `frontend/src/test/setup.ts`; jsdom globals, API mocks |

### CI Testing (GitHub Actions)

`.github/workflows/ci.yml` runs three independent jobs on every `push` and
`pull_request` to `main`:

| Job | Test Command | Artifacts |
| --- | --- | --- |
| **Frontend CI** | `npm ci` → `npm run lint` → `npm run typecheck` → `CI=true npm test` → `npm run build` | lint errors, type errors, test results, build bundle |
| **Backend CI** | `pip install -r requirements-dev.txt` → `ruff check .` → `mypy .` → `pytest -q` | lint errors, type errors, test results |
| **Schema Validation** | `pip install -r backend/requirements-dev.txt` → `python scripts/validate_schemas.py` | JSON/YAML parse errors, OpenAPI validity, JSON Schema validity, Pydantic model schema generation, TypeScript schema type-check (if `frontend/tsconfig.json` exists) |

All jobs have read-only repository permissions and cancel superseded runs on the same ref.

## Troubleshooting Tests

### Common Issues

| Problem | Resolution |
| --- | --- |
| `ModuleNotFoundError: No module named 'rank_bm25'` | Install: `python -m pip install rank-bm25` (should be in `requirements-dev.txt`) |
| `ChromaCannotInitializeSessionError` | Default suite fakes Chroma; ensure `fake_chroma_client` fixture is used; for real Chroma, set up `CHROMA_PERSIST_DIRECTORY` |
| `mypy: No module named '...'` | Ensure virtualenv is activated; run `python -m pip install -r backend/requirements-dev.txt` |
| `oxlint: command not found` | Ensure `npm ci` has been run in `frontend/`; `npm run lint` uses locally installed oxlint |
| `python -m pytest -q` hangs on Chroma cleanup | This indicates a Chroma session hold; the test suite best-effort cleans up; consider `RUN_MODEL_TESTS=0` (default) |
| `npm test` fails with Vitest jsdom errors | Ensure `frontend/package.json` has `"test": "vitest run"` and `vitest` is installed (`npm install --dev-deps`) |

### Test Skipping

- Default pytest suite: `python -m pytest -q` — skips `requires_model` and `requires_postgres`
- Opt-in real-service: `RUN_MODEL_TESTS=1 python -m pytest -q -m requires_model ...`
- Frontend vitest: all tests run in jsdom; no browser required; skip specific tests with
  `vitest run -t "pattern"` or run the full suite with `npm test`

## Testing Checklist (run before committing)

- [ ] `python -m pytest -q` passes (backend) — all fakes/isolated paths
- [ ] `python scripts/validate_schemas.py` passes (schema validation)
- [ ] `ruff check .` passes (backend lint)
- [ ] `mypy .` passes (backend type-check)
- [ ] `npm run lint` passes (frontend lint/oxlint)
- [ ] `npm run typecheck` passes (frontend tsc)
- [ ] `npm test` passes (frontend vitest suite)
- [ ] `npm run build` passes (frontend production build; known >500 kB chunk warning is pre-existing)
- [ ] No `.env` files or real secrets committed
- [ ] No unrelated refactoring introduced
- [ ] Documentation updated if API, env vars, or architecture changed
