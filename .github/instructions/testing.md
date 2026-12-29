# Testing Guidelines

## Backend Testing

```bash
# From backend/ with virtualenv activated
ruff check .
mypy .
python -m pytest -q              # default offline suite
python -m pytest -q -k guardrail # guardrail-specific tests
python scripts/validate_schemas.py # schema validation

# Opt-in real-service
RUN_MODEL_TESTS=1 python -m pytest -q -m requires_model tests/test_real_models.py
RUN_POSTGRES_TESTS=1 python -m pytest -q -m requires_postgres tests/test_real_models.py
```

## Frontend Testing

```bash
# From frontend/
npm run lint          # oxlint
npm run typecheck     # tsc -p tsconfig.app.json --noEmit
npm test              # vitest run
npm run build         # tsc -b && vite build
```

## Test Environments

- **Backend**: deterministic fakes; no Groq key or network required for default suite
- **Frontend**: jsdom (Vitest); no browser required
- **CI**: GitHub Actions runs `Frontend CI`, `Backend CI`, `Schema Validation` on every PR

## Acceptance Criteria Before PR

- [ ] `python -m pytest -q` passes (backend)
- [ ] `python scripts/validate_schemas.py` passes (schema validation)
- [ ] `ruff check .` passes (backend lint)
- [ ] `mypy .` passes (backend type-check)
- [ ] `npm run lint` passes (frontend lint/oxlint)
- [ ] `npm run typecheck` passes (frontend tsc)
- [ ] `npm test` passes (frontend vitest suite)
- [ ] `npm run build` passes (frontend build; known >500 kB chunk warning is pre-existing)
- [ ] No `.env` files or real secrets committed
- [ ] Documentation updated if API, env vars, or architecture changed
