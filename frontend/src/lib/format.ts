const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"] as const

export function formatBytes(bytes: number, decimals = 1): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B"
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), BYTE_UNITS.length - 1)
  const value = bytes / 1024 ** exponent
  const unit = BYTE_UNITS[exponent] ?? "B"
  const digits = exponent === 0 ? 0 : decimals
  return `${value.toFixed(digits).replace(/\.0+$/, "")} ${unit}`
}

function toDate(value: string | number | Date): Date | null {
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDateTime(value: string | number | Date): string {
  const date = toDate(value)
  if (!date) return "Unknown"
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}

export function formatDate(value: string | number | Date): string {
  const date = toDate(value)
  if (!date) return "Unknown"
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date)
}

export function formatTime(value: string | number | Date): string {
  const date = toDate(value)
  if (!date) return ""
  return new Intl.DateTimeFormat(undefined, { timeStyle: "short" }).format(date)
}

export function formatRelativeTime(value: string | number | Date, now: number = Date.now()): string {
  const date = toDate(value)
  if (!date) return "Unknown"
  const diffMs = Math.max(0, now - date.getTime())
  const minutes = Math.floor(diffMs / 60_000)
  if (minutes < 1) return "Just now"
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days === 1) return "Yesterday"
  if (days < 7) return `${days}d ago`
  return formatDate(date)
}

export function startOfLocalDay(value: Date): number {
  return new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime()
}

export type SessionGroupLabel = "Today" | "Yesterday" | "Previous"

export function sessionGroup(value: string | number | Date, now: Date = new Date()): SessionGroupLabel {
  const date = toDate(value)
  if (!date) return "Previous"
  const today = startOfLocalDay(now)
  const day = startOfLocalDay(date)
  const diffDays = Math.round((today - day) / 86_400_000)
  if (diffDays <= 0) return "Today"
  if (diffDays === 1) return "Yesterday"
  return "Previous"
}

export function formatScore(score: number | null | undefined): string {
  if (score === null || score === undefined || !Number.isFinite(score)) return "—"
  if (Math.abs(score) >= 10) return score.toFixed(2)
  return score.toFixed(3).replace(/0+$/, "").replace(/\.$/, "")
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—"
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(2)} s`
}

export function shortId(id: string, length = 8): string {
  return id.length <= length ? id : id.slice(0, length)
}

export function fileTypeLabel(extensionOrType: string): string {
  const cleaned = extensionOrType.replace(/^\./, "").trim().toUpperCase()
  if (cleaned === "MARKDOWN") return "MD"
  if (cleaned === "TEXT") return "TXT"
  return cleaned || "FILE"
}
