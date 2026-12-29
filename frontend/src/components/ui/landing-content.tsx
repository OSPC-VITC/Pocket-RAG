const FEATURES = [
  {
    title: "Backend RAG service",
    body: "Document ingestion with rollback-safe indexing, hybrid retrieval (semantic + persistent BM25 via RRF), cross-encoder reranking with fail-open fallback, versioned grounded prompts, multi-layer guardrails, and stateless /chat with citations.",
  },
  {
    title: "Provider abstraction",
    body: "ChromaDB local persistence by default, with an optional PostgreSQL / Supabase pgvector provider and SQL migration.",
  },
  {
    title: "Evaluation",
    body: "Inline or file-based labelled datasets across semantic, bm25, hybrid, and hybrid_reranked modes with MRR, Precision, Recall and NDCG at configurable k.",
  },
  {
    title: "Safe by default",
    body: "No hardcoded secrets, .env git-ignored, .env.example templates, sanitized error envelopes, request IDs, security headers, CORS allowlist, body-size limit and in-memory rate limiting.",
  },
  {
    title: "Frontend workspace",
    body: "A full-viewport landing hero with keyboard-accessible navigation and reduced-motion support, continued into a session-based RAG workspace for document management, grounded chat and citations.",
  },
  {
    title: "CI and automation",
    body: "Frontend CI, Backend CI, and Schema Validation GitHub Actions workflows on pushes and pull requests to main, plus weekly Dependabot updates for pip, npm and GitHub Actions.",
  },
  {
    title: "Pinned dependencies",
    body: "Runtime dependencies are pinned in backend/requirements.txt and test, lint, type-check and schema-validation tooling in backend/requirements-dev.txt.",
  },
  {
    title: "Schema validation",
    body: "scripts/validate_schemas.py checks generated schemas with jsonschema, openapi-spec-validator, PyYAML and tsc --noEmit, auto-skipping missing artifacts.",
  },
] as const

const TECH_STACK = [
  {
    layer: "Backend runtime",
    stack: "Python 3.13, FastAPI, Uvicorn, Pydantic v2, pydantic-settings",
    notes: "Pinned in backend/requirements.txt",
  },
  {
    layer: "RAG stack",
    stack: "Sentence Transformers, ChromaDB, rank-bm25, Groq SDK, psycopg (pgvector)",
    notes: "Providers selected via env",
  },
  {
    layer: "Document parsing",
    stack: "PyMuPDF, python-docx, pandas + openpyxl/xlrd",
    notes: "PDF, DOCX, TXT/MD, CSV, XLSX, XLS",
  },
  {
    layer: "Backend persistence",
    stack: "SQLite metadata + local file storage + persistent JSON BM25 + Chroma/pgvector",
    notes: "No SQLAlchemy/Alembic; raw parameterized SQL",
  },
  {
    layer: "Backend dev tools",
    stack: "pytest, pytest-asyncio, httpx, ruff, mypy",
    notes: "Pinned in backend/requirements-dev.txt",
  },
  {
    layer: "Frontend",
    stack: "React 19, Vite 8, TypeScript 7, Tailwind CSS v4, Radix UI, framer-motion, lucide-react",
    notes: "frontend/, npm 11, Node.js 24",
  },
  {
    layer: "Frontend fonts",
    stack: "Geist Variable (UI/body), Instrument Serif (display)",
    notes: "Self-hosted via @fontsource packages",
  },
  {
    layer: "Frontend tooling",
    stack: "oxlint, Vitest 5, Testing Library, jsdom",
    notes: "npm run lint, typecheck, test, build",
  },
  {
    layer: "Schema validation",
    stack: "scripts/validate_schemas.py, jsonschema, openapi-spec-validator, PyYAML, tsc --noEmit",
    notes: "Auto-skips missing artifacts",
  },
  {
    layer: "CI/CD and deps",
    stack: "GitHub Actions, Dependabot",
    notes: ".github/workflows/ci.yml, .github/dependabot.yml",
  },
] as const

export function LandingFeatures() {
  return (
    <section
      id="features"
      aria-labelledby="features-heading"
      className="landing-section"
    >
      <div className="landing-container">
        <div className="landing-intro">
          <p className="landing-eyebrow">Pocket-RAG</p>
          <h2 id="features-heading" className="landing-heading">
            Lightweight retrieval,
            <br />
            <em>grounded in your documents.</em>
          </h2>
          <p className="landing-lead">
            Pocket-RAG is a lightweight, stateless retrieval-augmented
            generation (RAG) project organized as a Python FastAPI backend
            (<code>backend/</code>) and a TypeScript React frontend
            (<code>frontend/</code>). The repository also includes CI/CD
            workflows, Dependabot, and a schema-validation script.
          </p>
        </div>

        <div className="landing-status">
          <p className="landing-status__label">Current status</p>
          <p className="landing-status__body">
            The FastAPI backend is implemented under <code>backend/</code>:
            ingestion for PDF/DOCX/TXT/MD/CSV/XLSX/XLS, preprocessing,
            chunking, Sentence Transformers embeddings, ChromaDB (default) or
            Supabase pgvector storage, persistent BM25, hybrid RRF retrieval,
            CrossEncoder reranking, retrieval evaluation
            (MRR/Precision/Recall/NDCG), Groq answer generation with
            guardrails, observability, tests and docs. The frontend under{" "}
            <code>frontend/</code> delivers the landing page and a
            session-based RAG workspace wired to the API.
          </p>
        </div>

        <div className="landing-block">
          <h3 className="landing-subhead">Features</h3>
          <ul className="landing-feature-grid">
            {FEATURES.map((feature, index) => (
              <li key={feature.title} className="landing-feature">
                <span className="landing-feature__index" aria-hidden="true">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <h4 className="landing-feature__title">{feature.title}</h4>
                <p className="landing-feature__body">{feature.body}</p>
              </li>
            ))}
          </ul>
        </div>

        <div className="landing-block">
          <h3 className="landing-subhead">Tech stack</h3>
          <div
            className="landing-table-wrap"
            role="region"
            aria-label="Tech stack table"
            tabIndex={0}
          >
            <table className="landing-table">
              <thead>
                <tr>
                  <th scope="col">Layer</th>
                  <th scope="col">Stack / tooling</th>
                  <th scope="col">Notes</th>
                </tr>
              </thead>
              <tbody>
                {TECH_STACK.map((row) => (
                  <tr key={row.layer}>
                    <th scope="row">{row.layer}</th>
                    <td>{row.stack}</td>
                    <td>{row.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  )
}

export function LandingFooter() {
  return (
    <footer className="landing-footer">
      <div className="landing-container">
        <div className="landing-footer__top">
          <div>
            <p className="landing-footer__brand" aria-label="Pocket-RAG">
              Pocket<span className="landing-footer__accent">-</span>
              <em>RAG</em>
            </p>
            <p className="landing-footer__blurb">
              A lightweight, stateless RAG workspace. Bring your documents, ask
              in plain language, and trace every answer back to the sources it
              came from.
            </p>
          </div>

          <nav aria-label="Footer" className="landing-footer__nav">
            <a className="landing-footer__link" href="#overview">
              Overview
            </a>
            <a className="landing-footer__link" href="#features">
              Features
            </a>
            <a className="landing-footer__link" href="#/app">
              Open workspace
            </a>
          </nav>
        </div>

        <div className="landing-footer__bottom">
          <p>FastAPI · React · ChromaDB / pgvector · Groq</p>
          <p>CI/CD · Dependabot · Schema validation</p>
        </div>
      </div>
    </footer>
  )
}
