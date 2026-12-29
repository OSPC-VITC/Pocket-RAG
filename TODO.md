# TODO.md - Development Roadmap

## Pending
- Wire landing page hero CTA to `/api/v1/ingest` or onboarding flow
- Implement server-side sessions and conversation history persistence
- Add streaming chat endpoint (`POST /api/v1/chat/stream`)
- Add Supabase pgvector provider production hardening
- Create labelled evaluation dataset (`evaluation_dataset.json`)
- Add OAuth2 / API-key authentication layer for public deployment
- Replace in-memory rate limit with distributed store (Redis)
- Add OpenTelemetry / Prometheus metrics exporter
- Add containerized deployment (Dockerfile, deployment manifests)

## In Progress
- Frontend Guardrail error message cleanup (already completed in PR #5)
- Glass opacity refinement across main panel, sidebar, composer (already completed)
- Playwright QA at 360/768/1024/1440/1920 visual checks (already completed)

## Completed
- Backend intent-aware guardrails (input/keyword/system/context/output guards)
- Simplified landing page: hero + Get Started only
- Removed architecture UI from workspace
- Refined glass opacity (main panel: `rgb(10 13 12 / 0.45)`, sidebar, composer)
- PR #5 committed and pushed: `ae66304` (backend) + `1b293f9` (frontend)
- Schema validation CI fix: JSONC tsconfig parsing
- Backend verification: `pytest` 257 passed, 3 skipped; `ruff check` passed; `mypy` passed (126 files)
- Frontend verification: `npm run typecheck`, `npm test -- --run` (4 passed), `npm run lint` (0 errors), `npm run build` (existing >500 kB chunk warning)
- Playwright visual QA at 360/768/1024/1440/1920 on landing and workspace

## Future Improvements
- Server-side conversation memory with `POST /api/v1/sessions`
- Streaming chat responses via SSE/WebSocket
- Multi-tenant workspace scoping
- RAGAS evaluation harness for answer quality
- Cached embedding layer for high-throughput ingestion
- Image OCR pipeline (scanned PDF support)
- Real-time collaboration features
- Admin dashboard for document management and metrics

## Known Issues
- No authentication/authorization; service must be behind authenticated gateway for production
- Rate limiting is in-memory and per-process; resets on restart
- Metrics are in-process only; no Prometheus/OpenTelemetry exporter
- `DEBUG`, `SECRET_KEY` (signing), `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are parsed/
  reserved but not used by current features
- PDF parsing is text-based only; scanned/image-only PDFs yield parse errors (no OCR)
- XLS reading uses deprecated `xlrd` engine through pandas; may require revisiting
- No automatic data migration between vector stores (chroma ↔ pgvector)
- BM25 JSON index is single-node; no multi-writer coordination
- Default test suite runs offline with fakes; real model/Postgres tests opt-in only
- No labelled dataset shipped; `POST /evaluate` requires inline labels or configured file
- Frontend landing page not yet wired to API endpoints
- Glass opacity values were refined ~5-10 percentage points; verify visual QA at all breakpoints