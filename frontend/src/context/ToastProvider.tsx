import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { AlertTriangle, Check, Info, X } from "lucide-react"

import { createId } from "@/lib/id"
import { cn } from "@/lib/utils"
import {
  ToastContext,
  type ToastApi,
  type ToastItem,
  type ToastOptions,
  type ToastTone,
} from "@/context/toast-context"

const TONE_ICON: Record<ToastTone, typeof Check> = {
  success: Check,
  error: AlertTriangle,
  info: Info,
}

interface ToastViewportProps {
  items: ToastItem[]
  onDismiss: (id: string) => void
}

export function ToastViewport({ items, onDismiss }: ToastViewportProps) {
  return (
    <div className="toast-viewport" aria-live="polite" aria-label="Notifications">
      {items.map((item) => {
        const Icon = TONE_ICON[item.tone]
        return (
          <div
            key={item.id}
            role={item.tone === "error" ? "alert" : "status"}
            className={cn("toast-item", `toast-item--${item.tone}`)}
          >
            <span className="toast-icon" aria-hidden="true">
              <Icon className="size-4" strokeWidth={1.8} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-paper">{item.title}</p>
              {item.description ? (
                <p className="mt-0.5 text-xs leading-relaxed text-paper-muted">{item.description}</p>
              ) : null}
            </div>
            <button
              type="button"
              className="icon-btn size-9 shrink-0"
              aria-label="Dismiss notification"
              onClick={() => onDismiss(item.id)}
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>
        )
      })}
    </div>
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const timers = useRef(new Map<string, number>())

  const dismiss = useCallback((id: string) => {
    const timer = timers.current.get(id)
    if (timer !== undefined) {
      window.clearTimeout(timer)
      timers.current.delete(id)
    }
    setItems((current) => current.filter((item) => item.id !== id))
  }, [])

  const toast = useCallback(
    (options: ToastOptions) => {
      const id = createId("toast")
      const tone = options.tone ?? "info"
      const durationMs = options.durationMs ?? (tone === "error" ? 7000 : 4500)
      const item: ToastItem = {
        id,
        title: options.title,
        description: options.description,
        tone,
        durationMs,
      }
      setItems((current) => [...current.slice(-3), item])
      const timer = window.setTimeout(() => dismiss(id), durationMs)
      timers.current.set(id, timer)
    },
    [dismiss],
  )

  useEffect(() => {
    const currentTimers = timers.current
    return () => {
      for (const timer of currentTimers.values()) window.clearTimeout(timer)
      currentTimers.clear()
    }
  }, [])

  const api = useMemo<ToastApi>(() => ({ toast, dismiss }), [toast, dismiss])

  return (
    <ToastContext.Provider value={api}>
      {children}
      <ToastViewport items={items} onDismiss={dismiss} />
    </ToastContext.Provider>
  )
}
