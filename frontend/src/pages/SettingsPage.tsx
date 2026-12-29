import { CheckCircle2, RefreshCw, XCircle } from "lucide-react"

import { useBackend } from "@/context/backend-context"
import { useSessions } from "@/context/session-context"
import { useDocuments } from "@/hooks/useDocuments"
import { shortId } from "@/lib/format"
import { backendStatusCopy } from "@/lib/health"
import { API_BASE_URL } from "@/services/api/client"
import {
  ACTIVE_SESSION_STORAGE_KEY,
  SESSIONS_STORAGE_KEY,
  workspaceIdForSession,
} from "@/services/api/sessions"

function yesNo(value: boolean): string {
  return value ? "Yes" : "No"
}

/** Actual backend configuration, readiness, and browser-session workspace details. */
export function SettingsPage() {
  const { config, configSource, health, refreshHealth } = useBackend()
  const { activeSession } = useSessions()
  const { documents, loaded, error } = useDocuments()

  const status = backendStatusCopy(health, config)
  const readiness = health.readiness
  const checks = readiness ? Object.entries(readiness.checks) : []

  return (
    <div className="glass-panel page-scroll">
      <div className="page-inner">
        <header className="page-head">
          <div className="min-w-0">
            <p className="page-eyebrow">Workspace</p>
            <h1 className="page-title">Settings</h1>
            <p className="page-subtitle">
              Live backend configuration, readiness checks and the browser-local conversation
              workspace. Values come from <code>GET /api/v1/config</code> and{" "}
              <code>GET /health/ready</code>.
            </p>
          </div>
          <span className={`status-pill status-pill--${health.state}`} title={status.detail}>
            <span className={`status-dot status-dot--${health.state}`} aria-hidden="true" />
            <span className="status-pill__label">{status.label}</span>
          </span>
        </header>

        <section className="page-section" aria-labelledby="backend-heading">
          <div className="page-section__head">
            <div>
              <h2 id="backend-heading" className="page-section__title">
                Backend connection
              </h2>
              <p className="page-section__meta" role="status" aria-live="polite">
                {status.detail}
                {health.checkedAt
                  ? ` · checked ${new Date(health.checkedAt).toLocaleTimeString()}`
                  : ""}
              </p>
            </div>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => void refreshHealth()}
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Refresh health
            </button>
          </div>

          <dl className="kv-grid">
            <div className="kv-row">
              <dt className="detail-key">API base URL</dt>
              <dd className="detail-value font-mono text-[0.78rem]">{API_BASE_URL}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Service</dt>
              <dd className="detail-value">
                {readiness?.service ?? config.service}
                {config.version ? ` · v${config.version}` : ""}
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Readiness status</dt>
              <dd className="detail-value">
                {readiness
                  ? `${readiness.status}${readiness.degraded ? " · degraded" : ""}`
                  : health.state === "offline"
                    ? (health.message ?? "Backend unreachable")
                    : "Pending first health check"}
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Config source</dt>
              <dd className="detail-value">
                {configSource === "backend"
                  ? "Live backend response"
                  : "Documented fallback defaults (backend config endpoint unavailable)"}
              </dd>
            </div>
          </dl>
        </section>

        <section className="page-section" aria-labelledby="config-heading">
          <div className="page-section__head">
            <div>
              <h2 id="config-heading" className="page-section__title">
                Retrieval and upload configuration
              </h2>
              <p className="page-section__meta">
                Limits enforced by the backend for this workspace.
              </p>
            </div>
          </div>

          <dl className="kv-grid">
            <div className="kv-row">
              <dt className="detail-key">API prefix</dt>
              <dd className="detail-value font-mono text-[0.78rem]">{config.api_v1_prefix}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Max upload size</dt>
              <dd className="detail-value">{config.max_upload_size_mb} MB per file</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Max batch files</dt>
              <dd className="detail-value">{config.max_batch_files} files per batch</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Max query length</dt>
              <dd className="detail-value">{config.max_query_length.toLocaleString()} characters</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Max context tokens</dt>
              <dd className="detail-value">{config.max_context_tokens.toLocaleString()} tokens</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Allowed extensions</dt>
              <dd className="detail-value">
                <span className="tag-row">
                  {config.allowed_extensions.map((extension) => (
                    <span key={extension} className="arch-tag">
                      {extension}
                    </span>
                  ))}
                </span>
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Retrieval modes</dt>
              <dd className="detail-value">
                <span className="tag-row">
                  {config.retrieval_modes.map((mode) => (
                    <span key={mode} className="arch-tag">
                      {mode}
                    </span>
                  ))}
                </span>
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Reranker enabled</dt>
              <dd className="detail-value">{yesNo(config.reranker_enabled)}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Streaming supported</dt>
              <dd className="detail-value">{yesNo(config.streaming_supported)}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Session history supported</dt>
              <dd className="detail-value">{yesNo(config.session_history_supported)}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Workspace scoping supported</dt>
              <dd className="detail-value">{yesNo(config.workspace_scoping_supported)}</dd>
            </div>
          </dl>
        </section>

        <section className="page-section" aria-labelledby="checks-settings-heading">
          <div className="page-section__head">
            <div>
              <h2 id="checks-settings-heading" className="page-section__title">
                Readiness checks
              </h2>
              <p className="page-section__meta">
                {checks.length > 0
                  ? `${checks.filter(([, check]) => check.ok).length} of ${checks.length} checks passing`
                  : "No readiness details returned yet"}
              </p>
            </div>
          </div>

          {checks.length > 0 ? (
            <ul className="readiness-list" aria-label="Readiness check summary">
              {checks.map(([name, check]) => (
                <li key={name} className="readiness-row">
                  <span
                    className={`readiness-row__icon ${check.ok ? "readiness-row__icon--ok" : "readiness-row__icon--fail"}`}
                    aria-hidden="true"
                  >
                    {check.ok ? (
                      <CheckCircle2 className="size-4" />
                    ) : (
                      <XCircle className="size-4" />
                    )}
                  </span>
                  <span className="readiness-row__name">{name.replace(/_/g, " ")}</span>
                  <span className="readiness-row__meta">
                    {check.required ? "required" : "optional"} · {check.ok ? "ok" : "failed"}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
        </section>

        <section className="page-section" aria-labelledby="session-heading">
          <div className="page-section__head">
            <div>
              <h2 id="session-heading" className="page-section__title">
                Conversation workspace
              </h2>
              <p className="page-section__meta">
                Sessions are local to this browser; no account or profile is involved.
              </p>
            </div>
          </div>

          <dl className="kv-grid">
            <div className="kv-row">
              <dt className="detail-key">Active conversation</dt>
              <dd className="detail-value">{activeSession.title}</dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Session ID</dt>
              <dd className="detail-value break-all font-mono text-[0.78rem]">
                {activeSession.id}
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Retrieval workspace</dt>
              <dd className="detail-value break-all font-mono text-[0.78rem]">
                {workspaceIdForSession(activeSession.id)}
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Documents in workspace</dt>
              <dd className="detail-value">
                {error && !loaded
                  ? `Unavailable — ${error}`
                  : loaded
                    ? `${documents.length} document${documents.length === 1 ? "" : "s"}`
                    : "Loading…"}
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Browser storage</dt>
              <dd className="detail-value">
                <code>{SESSIONS_STORAGE_KEY}</code> and <code>{ACTIVE_SESSION_STORAGE_KEY}</code>
                ; the backend stores no conversations.
              </dd>
            </div>
            <div className="kv-row">
              <dt className="detail-key">Backend session API</dt>
              <dd className="detail-value">
                Not implemented (workspace {shortId(activeSession.id, 8)} is sent as{" "}
                <code>metadata.workspace_id</code> on uploads and{" "}
                <code>filters.workspace_id</code> on chat requests).
              </dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  )
}
