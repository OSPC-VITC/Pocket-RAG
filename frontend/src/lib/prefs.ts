export interface UiPreferences {
  sidebarCollapsed: boolean
  contextPanelOpen: boolean
}

const UI_PREFS_KEY = "pocket-rag:ui:v1"

const DEFAULT_UI_PREFERENCES: UiPreferences = {
  sidebarCollapsed: false,
  contextPanelOpen: false,
}

export function loadUiPreferences(): UiPreferences {
  try {
    const raw = window.localStorage.getItem(UI_PREFS_KEY)
    if (!raw) return DEFAULT_UI_PREFERENCES
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== "object") return DEFAULT_UI_PREFERENCES
    const record = parsed as Record<string, unknown>
    return {
      sidebarCollapsed: record.sidebarCollapsed === true,
      contextPanelOpen: record.contextPanelOpen === true,
    }
  } catch {
    return DEFAULT_UI_PREFERENCES
  }
}

export function saveUiPreferences(preferences: UiPreferences): void {
  try {
    window.localStorage.setItem(UI_PREFS_KEY, JSON.stringify(preferences))
  } catch {
    // Preference persistence is best effort; the UI still works without storage.
  }
}
