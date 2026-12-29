import { createContext, useContext } from "react"

export type ToastTone = "success" | "error" | "info"

export interface ToastOptions {
  title: string
  description?: string
  tone?: ToastTone
  durationMs?: number
}

export interface ToastItem extends Required<Omit<ToastOptions, "description">> {
  id: string
  description?: string
}

export interface ToastApi {
  toast: (options: ToastOptions) => void
  dismiss: (id: string) => void
}

export const ToastContext = createContext<ToastApi | null>(null)

export function useToast(): ToastApi {
  const context = useContext(ToastContext)
  if (!context) throw new Error("useToast must be used inside ToastProvider")
  return context
}
