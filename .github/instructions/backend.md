# Backend Guidelines

## Setup

```bash
# From repository root
python -m venv .venv
source .venv/bin/activate  # or .\.venv\Scripts\activate on Windows
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
python -m pip install -r backend/requirements-dev.txt
```

## Environment

```bash
cp backend/.env.example backend/.env
# Edit backend/.env with local values; never commit real secrets
```

## Running

```bash
# From backend/
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Testing

```bash
# Full backend suite
ruff check .
mypy .
python -m pytest -q

# Schema validation
python scripts/validate_schemas.py

# Opt-in real-service tests
RUN_MODEL_TESTS=1 python -m pytest -q -m requires_model tests/test_real_models.py
RUN_POSTGRES_TESTS=1 python -m pytest -q -m requires_postgres tests/test_real_models.py
```

## Code Conventions

- Format with **ruff**: `ruff check .` and `ruff format .`
- Type-check with **mypy**: `mypy .`
- Guardrails are independent layers; do not replace one with another
- New env vars: add to `backend/.env.example` and `backend/CONFIGURATION.md`
- Never commit `.env` files or real secrets
- Error envelope: `{"error":{"code","message","request_id","details?"}}`

## Key Modules

- `backend/app/guardrails/` — multi-layer guardrail system
- `backend/app/pipeline/rag_pipeline.py` — RAG chat orchestration
- `backend/app/dependencies.py` — AppContainer construction
- `backend/app/ingestion/` — document parsing and chunking
- `backend/app/retrieval/` — hybrid RRF retrieval, BM25, reranking
- `backend/app/generation/` — Groq LLM integration
- `backend/app/observability/` — logging, metrics, tracing

## API Reference

See [`backend/API.md`](../backend/API.md) for all endpoints, request/response envelopes,
error codes, and example requests.
