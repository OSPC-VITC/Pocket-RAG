import { UploadCloud } from "lucide-react"
import { useRef, useState, type ChangeEvent, type DragEvent } from "react"

import { useBackend } from "@/context/backend-context"
import { useDocuments } from "@/hooks/useDocuments"
import { cn } from "@/lib/utils"

/**
 * Drop zone + file picker. Files go straight to the documents provider, which
 * validates them against the backend config and tracks upload/indexing state.
 */
export function FileUploader() {
  const { config, configSource } = useBackend()
  const { uploadFiles } = useDocuments()
  const inputRef = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)
  const [dragging, setDragging] = useState(false)

  const extensions = config.allowed_extensions
    .map((extension) => extension.replace(/^\./, "").toUpperCase())
    .join(", ")
  const accept = config.allowed_extensions.join(",")

  const submitFiles = (files: File[]) => {
    if (files.length === 0) return
    void uploadFiles(files)
  }

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ""
    submitFiles(files)
  }

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    dragDepth.current += 1
    setDragging(true)
  }

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = "copy"
  }

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setDragging(false)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    submitFiles(Array.from(event.dataTransfer.files))
  }

  return (
    <div
      id="document-uploader"
      className={cn("uploader", dragging && "uploader--dragging")}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      data-testid="file-uploader"
    >
      <span className="uploader__icon" aria-hidden="true">
        <UploadCloud className="size-5" />
      </span>
      <p className="uploader__title">Drop files to add them to this workspace</p>
      <p className="uploader__text">
        Each file is parsed, chunked, embedded and indexed before it can be queried. Nothing is
        marked ready until the backend confirms it.
      </p>

      <div className="uploader__actions">
        <input
          id="document-file-input"
          ref={inputRef}
          type="file"
          multiple
          accept={accept}
          className="hidden"
          onChange={handleInputChange}
          data-testid="file-input"
        />
        <button
          type="button"
          className="btn btn--primary"
          onClick={() => inputRef.current?.click()}
        >
          <UploadCloud className="size-4" aria-hidden="true" />
          Choose files
        </button>
      </div>

      <p className="uploader__meta">
        Up to {config.max_batch_files} files per batch · {config.max_upload_size_mb} MB per file
        <br />
        {extensions}
        {configSource === "fallback" ? " · documented defaults" : ""}
      </p>
    </div>
  )
}
