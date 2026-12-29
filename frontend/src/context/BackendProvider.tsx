import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react"

import { BackendContext, type BackendContextValue } from "@/context/backend-context"
import { configApi, DEFAULT_PUBLIC_CONFIG } from "@/services/api/config"
import { healthApi } from "@/services/api/health"
import { toApiError } from "@/services/api/client"
import type { BackendHealth, PublicConfig } from "@/types/document"

const HEALTH_POLL_MS = 30_000

const INITIAL_HEALTH: BackendHealth = {
  state: "checking",
  readiness: null,
  checkedAt: null,
}

export function BackendProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<PublicConfig>(DEFAULT_PUBLIC_CONFIG)
  const [configSource, setConfigSource] = useState<"backend" | "fallback">("fallback")
  const [health, setHealth] = useState<BackendHealth>(INITIAL_HEALTH)
  const inFlight = useRef(false)

  useEffect(() => {
    let cancelled = false
    configApi
      .get()
      .then((remote) => {
        if (cancelled) return
        setConfig({ ...DEFAULT_PUBLIC_CONFIG, ...remote })
        setConfigSource("backend")
      })
      .catch(() => {
        if (!cancelled) setConfigSource("fallback")
      })
    return () => {
      cancelled = true
    }
  }, [])

  const refreshHealth = useCallback(async () => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      const next = await healthApi.getHealth()
      setHealth(next)
    } catch (error) {
      setHealth({
        state: "offline",
        readiness: null,
        message: toApiError(error).message,
        checkedAt: Date.now(),
      })
    } finally {
      inFlight.current = false
    }
  }, [])

  useEffect(() => {
    void refreshHealth()
    const interval = window.setInterval(() => void refreshHealth(), HEALTH_POLL_MS)
    const onFocus = () => void refreshHealth()
    const onVisibility = () => {
      if (document.visibilityState === "visible") void refreshHealth()
    }
    window.addEventListener("focus", onFocus)
    document.addEventListener("visibilitychange", onVisibility)
    return () => {
      window.clearInterval(interval)
      window.removeEventListener("focus", onFocus)
      document.removeEventListener("visibilitychange", onVisibility)
    }
  }, [refreshHealth])

  const value = useMemo<BackendContextValue>(
    () => ({ config, configSource, health, refreshHealth }),
    [config, configSource, health, refreshHealth],
  )

  return <BackendContext.Provider value={value}>{children}</BackendContext.Provider>
}
