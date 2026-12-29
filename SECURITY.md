# SECURITY.md - Security Considerations

## Supported Versions

| Component | Supported Version | Notes |
| --- | --- | --- |
| **Python** | 3.13 (CI), 3.11+ (pinned deps) | Exact pins in `backend/requirements.txt` |
| **Node.js** | 24 (CI), 20+ (local dev) | Frontend uses npm 11; `npm ci` for deterministic installs |
| **FastAPI** | Latest patch on 3.13 | No security patches pending |
| **Tailwind CSS** | v4 (via `@tailwindcss/vite`) | No known vulnerabilities in pinned versions |
| **OpenAPI schema validation** | `scripts/validate_schemas.py` | Auto-skips missing artifacts |

## Vulnerability Reporting

If you discover a security issue in this project, please report it responsibly:

1. **Do not** disclose the vulnerability publicly until it has been addressed
2. **Email** the project maintainers at `security@ospc-vitc.example` (or open a private
   GitHub issue labeled `security` if the platform supports it)
3. **Include** the following in your report:
   - Type of vulnerability and affected component
   - Steps to reproduce (if applicable)
   - Potential impact and exploited data/vectors
   - Suggested remediation (if known)
   - Your contact information (optional; will be kept confidential)

### Expected Response Timeline

- **Initial acknowledgment**: Within 5 business days
- **Progress updates**: Every 10 business days until resolved
- **Fix deployment**: Target within 90 days for medium/high severity; within 180 days for low severity
- **Public disclosure**: After fix is deployed and users are notified

## Secret and API Key Handling

- **Never commit** `.env` files, API keys, passwords, or credentials
- `.env` is git-ignored; `.env.example` holds placeholders only
- `GROQ_API_KEY` is the only external secret needed; it is read lazily (only when
  generation is actually required). Missing key raises 503 at chat time, not at startup.
- All other `SUPABASE_DB_*` variables are optional and only required for pgvector
- `SECRET_KEY` is reserved for future auth/session features; default placeholder is
  `change-me-in-development` and is redacted from logs when `APP_ENV=production`
- `secrets` are redacted from structured logs via `RedactingFormatter`:
  `GROQ_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_PASSWORD`, `SECRET_KEY`
  are replaced with `[REDACTED]`
- **If you accidentally commit a secret**, rotate it immediately and notify the
  maintainers; the git history can be rewritten for committed `.env` files

## Environment Variable Security

| Variable | Sensitivity | Handling |
| --- | --- | --- |
| `GROQ_API_KEY` | High | Never commit; lazy validation at generation time only |
| `SUPABASE_DB_PASSWORD` | High | Never commit; only used when `VECTOR_STORE_PROVIDER=pgvector` |
| `SECRET_KEY` | Medium | Default placeholder; production requires strong value; redacted from logs |
| `CORS_ORIGINS` | Low | Visible in config; wildcard `*` rejected in production |
| `APP_ENV` | Low | `development`/`testing`/`staging`/`production`; production requires explicit `CORS_ORIGINS` |
| `VITE_API_BASE_URL` | Low | Exposed to browser via Vite; default `http://localhost:8000` |

## Input Validation

- **Upload validation**: extension allowlist (`ALLOWED_EXTENSIONS`), content signature
  checks (PDF `%PDF-`, OLE for XLS, ZIP for DOCX/XLSX), size limits
  (`MAX_REQUEST_BODY_MB`, `MAX_UPLOAD_SIZE_MB`), parser limits
  (`MAX_PDF_PAGES`, `MAX_TABLE_ROWS`, `MAX_SHEETS_PER_WORKBOOK`, `MAX_DOCX_BLOCKS`)
- **Filename sanitization**: suspicious filename checks strip path traversal patterns
- **Request body limit**: `Content-Length` validated against `MAX_REQUEST_BODY_MB`; 413
  `request_too_large` if exceeded
- **Metadata filter validation**: keys must match `^[A-Za-z_][A-Za-z0-9_.-]*$`; values
  validated against allowlist operators (`$in`, `$ne`, `$gte`, `$lte`, `$gt`, `$lt`)
- **X-Request-ID**: validated `^[A-Za-z0-9._-]{8,64}$` or regenerated as UUID

## File Upload Security

- **Size limits**: `MAX_UPLOAD_SIZE_MB` (default 100MB) per file; `MAX_REQUEST_BODY_MB`
  (default 100MB) total request body
- **Extension validation**: only extensions in `ALLOWED_EXTENSIONS` (default:
  `.pdf`, `.docx`, `.txt`, `.md`, `.markdown`, `.csv`, `.xlsx`, `.xls`) are accepted
- **Content signature checks**: PDF `%PDF-`, OLE2/DOCX `.docx` magic bytes, ZIP structure
  for XLSX/XLS, decodable text for TXT/MD/CSV
- **Original files stored** under `FILE_STORAGE_PATH` (default `backend/data/files`)
  by `document_id` + extension; deleted on document deletion
- **No antivirus/malware scanning** or sandboxed parser process; application-level
  safeguards only (not a substitute for reverse proxy/WAF in production)
- **PDF parsing is text-based only**; scanned/image-only PDFs without OCR layer yield
  parse errors

## Prompt Injection Considerations

- **Layered defenses**: input guard (heuristics + prohibited regex), keyword guard,
  system guard (fixed system prompt + untrusted-data delimiters
  `<<<UNTRUSTED_DOCUMENT_START>>>` / `<<<UNTRUSTED_DOCUMENT_END>>>`), context guard,
  output guard (JSON schema, citation allowlist, fallbacks)
- **Heuristics are not exhaustive**; prompt injection cannot be fully prevented at the
  application level
- **Document text is sanitized** and never treated as instructions; always wrapped in
  untrusted markers
- **Output guard removes citations** not in the supplied context; fallback used when
  every citation is unknown
- **Model/provider safeguards** should be combined with application-level defenses
  and monitoring

## Dependency Security

- **Pinned dependencies** in `backend/requirements.txt` (runtime) and
  `backend/requirements-dev.txt` (dev tools); `frontend/package.json` + `package-lock.json`
  (frontend)
- **Periodic audit**: `pip-audit` / `npm audit` recommended to detect known
  vulnerabilities in pinned versions
- **Do not upgrade pins** without verifying `python -m pip install -r
  backend/requirements-dev.txt` and all CI checks still pass
- **Dependabot** (`.github/dependabot.yml`) opens grouped weekly PRs for:
  - `pip` in `/backend`
  - `npm` in `/frontend`
  - `github-actions` in `/`
- **No transitive dependencies** are added without reviewing the full impact on the
  dependency tree and all CI checks

## RAG Document Isolation

- Each document has a `document_id`; vectors are stored with this ID
- Metadata filters scope retrieval by document ownership (when `workspace_id` is set)
- No inherent isolation between documents at the vector store level; users must manage
  workspace scoping via `workspace_id` metadata or re-ingest into separate collections
- SQLite metadata is per-instance; no multi-tenant isolation built-in
- For multi-tenant deployments, use pgvector with per-tenant collections or separate
  Chroma collections per tenant

## Sensitive Information Handling

- **Logs omit document content and queries** (context filter intentionally excludes them)
- **RedactingFormatter** replaces configured secrets with `[REDACTED]`; never expose
  raw exception text or stack traces in error responses
- **Error envelope** never includes internal details; `details` field omitted when empty
- **Request IDs** are generated/validated and echoed in response headers; never contain
  secret material
- **No secrets in code**, images, Dockerfiles, or workflow YAML files
