import { LoaderCircle, X } from "lucide-react"
import { Dialog } from "radix-ui"
import { useId, type ReactNode } from "react"

export interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: ReactNode
  children?: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  tone?: "danger" | "default"
  busy?: boolean
  onConfirm: () => void
}

/** Accessible confirmation dialog built on the Radix Dialog primitive. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "danger",
  busy = false,
  onConfirm,
}: ConfirmDialogProps) {
  const titleId = useId()
  const descriptionId = useId()

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!busy) onOpenChange(next)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content
          className="dialog-content"
          aria-labelledby={titleId}
          aria-describedby={description ? descriptionId : undefined}
          onEscapeKeyDown={(event) => {
            if (busy) event.preventDefault()
          }}
        >
          <div className="dialog-head">
            <div className="min-w-0">
              <Dialog.Title id={titleId} className="dialog-title">
                {title}
              </Dialog.Title>
              {description ? (
                <Dialog.Description id={descriptionId} className="dialog-desc">
                  {description}
                </Dialog.Description>
              ) : null}
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                className="icon-btn icon-btn--sm"
                aria-label="Close dialog"
                disabled={busy}
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </Dialog.Close>
          </div>

          {children ? <div className="dialog-body">{children}</div> : null}

          <div className="dialog-foot">
            <Dialog.Close asChild>
              <button type="button" className="btn btn--ghost" disabled={busy}>
                {cancelLabel}
              </button>
            </Dialog.Close>
            <button
              type="button"
              className={`btn ${tone === "danger" ? "btn--danger" : "btn--primary"}`}
              disabled={busy}
              onClick={onConfirm}
            >
              {busy ? (
                <LoaderCircle className="size-4 spinner" aria-hidden="true" />
              ) : null}
              {confirmLabel}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
