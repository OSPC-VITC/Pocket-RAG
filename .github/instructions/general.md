# General Guidelines

## Repository Overview

Pocket-RAG is a stateless RAG application with a Python FastAPI backend and a TypeScript
React frontend. See [`README.md`](../README.md) for an overview.

## Code of Conduct

All contributors must follow the [`CODE_OF_CONDUCT.md`](../CODE_OF_CONDUCT.md).

## Standard Workflow

1. **Fork** the repository and clone locally
2. **Create a branch**: `git checkout -b feat/<short-description>` or `git checkout -b fix/<short-description>`
3. **Make changes** following the project's coding conventions
4. **Run checks** before committing:
   - Backend: `ruff check .`, `mypy .`, `python -m pytest -q`, `python scripts/validate_schemas.py`
   - Frontend: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`
5. **Commit** with conventional commits: `type(scope): description`
6. **Open a PR** against `main`; fill the PR template
7. **Address feedback** from reviewers
7. **Squash-merge** into `main` after approval

## Useful Links

- [`AGENTS.md`](../AGENTS.md) — AI agent and developer instructions
- [`CONTRIBUTING.md`](../CONTRIBUTING.md) — contributor guidelines
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) — system architecture documentation
- [`DECISIONS.md`](../DECISIONS.md) — design decisions and trade-offs
- [`backend/API.md`](../backend/API.md) — API endpoints and schemas
- [`backend/CONFIGURATION.md`](../backend/CONFIGURATION.md) — environment variables
- [`TESTING.md`](../TESTING.md) — testing strategy and commands
- `.github/workflows/ci.yml` — CI/CD workflow configuration
- `.github/dependabot.yml` — dependency update configuration

## Getting Help

- Open an issue using the appropriate template
- Ask questions in the PR discussion
- Check the [GitHub Discussions](https://github.com/OSPC-VITC/Pocket-RAG/discussions) (if enabled)
