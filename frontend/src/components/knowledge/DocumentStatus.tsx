const OK_STATES = new Set(["indexed", "ready", "completed", "ingested"])
const ERROR_STATES = new Set(["failed", "error"])

/** Status pill for a backend document record. */
export function DocumentStatus({ status }: { status: string }) {
  const normalized = status.trim().toLowerCase() || "unknown"
  const tone = OK_STATES.has(normalized) ? "ok" : ERROR_STATES.has(normalized) ? "err" : "warn"
  const label =
    normalized === "indexed"
      ? "Indexed"
      : normalized.charAt(0).toUpperCase() + normalized.slice(1)
  return <span className={`chip chip--${tone}`}>{label}</span>
}
