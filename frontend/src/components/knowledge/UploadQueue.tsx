import {
  AlertTriangle,
  CheckCircle2,
  LoaderCircle,
  RotateCw,
  UploadCloud,
  X,
} from "lucide-react"

import { useDocuments } from "@/hooks/useDocuments"
import { formatBytes } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { UploadTask } from "@/types/document"

function taskSubtitle(task: UploadTask): string {
  switch (task.status) {
    case "uploading":
      return `Uploading ${task.progress}% · ${formatBytes(task.sizeBytes)}`
    case "processing":
      return `Indexing on the backend… · ${formatBytes(task.sizeBytes)}`
    case "indexed":
      return `Indexed and ready · ${formatBytes(task.sizeBytes)}`
    default:
      return `Failed · ${formatBytes(task.sizeBytes)}`
  }
}

function TaskIcon({ task }: { task: UploadTask }) {
  switch (task.status) {
    case "uploading":
      return <UploadCloud className="size-4" aria-hidden="true" />
    case "processing":
      return <LoaderCircle className="size-4 spinner" aria-hidden="true" />
    case "indexed":
      return <CheckCircle2 className="size-4" aria-hidden="true" />
    default:
      return <AlertTriangle className="size-4" aria-hidden="true" />
  }
}

/** Live upload and indexing progress for the active workspace. */
export function UploadQueue() {
  const { tasks, dismissTask, retryTask } = useDocuments()
  if (tasks.length === 0) return null

  return (
    <ul className="upload-list" aria-label="Uploads">
      {tasks.map((task) => {
        const active = task.status === "uploading" || task.status === "processing"
        return (
          <li key={task.id} className="upload-row" data-status={task.status}>
            <div className="upload-row__head">
              <span className="upload-row__icon" aria-hidden="true">
                <TaskIcon task={task} />
              </span>
              <div className="upload-row__body">
                <p className="upload-row__name" title={task.filename}>
                  {task.filename}
                </p>
                <p
                  className={cn(
                    "upload-row__sub",
                    task.status === "failed" && "text-[var(--danger-text)]",
                    task.status === "indexed" && "text-[var(--sage)]",
                  )}
                  role="status"
                  aria-live="polite"
                >
                  {taskSubtitle(task)}
                </p>
              </div>
              <div className="upload-row__actions">
                {task.status === "failed" && task.file ? (
                  <button
                    type="button"
                    className="btn btn--secondary btn--sm"
                    onClick={() => void retryTask(task.id)}
                    aria-label={`Retry uploading ${task.filename}`}
                  >
                    <RotateCw className="size-3.5" aria-hidden="true" />
                    Retry
                  </button>
                ) : null}
                {!active ? (
                  <button
                    type="button"
                    className="icon-btn icon-btn--sm"
                    onClick={() => dismissTask(task.id)}
                    aria-label={`Dismiss upload status for ${task.filename}`}
                    title="Dismiss"
                  >
                    <X className="size-4" aria-hidden="true" />
                  </button>
                ) : null}
              </div>
            </div>

            {task.status === "uploading" ? (
              <div
                className="progress"
                role="progressbar"
                aria-label={`Uploading ${task.filename}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={task.progress}
              >
                <div className="progress__bar" style={{ width: `${task.progress}%` }} />
              </div>
            ) : null}

            {task.status === "processing" ? (
              <div
                className="progress"
                role="progressbar"
                aria-label={`Indexing ${task.filename}`}
                aria-valuetext="Indexing on the backend"
              >
                <div className="progress__bar progress__bar--indeterminate" />
              </div>
            ) : null}

            {task.status === "failed" && task.error ? (
              <p className="upload-row__error" role="alert">
                {task.error}
              </p>
            ) : null}
          </li>
        )
      })}
    </ul>
  )
}
