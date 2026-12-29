import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react"

import { useBackend } from "@/context/backend-context"
import {
  DocumentsContext,
  type DocumentsContextValue,
  type PurgeWorkspaceResult,
} from "@/context/documents-context"
import { useSessions } from "@/context/session-context"
import { useToast } from "@/context/toast-context"
import { formatBytes } from "@/lib/format"
import { createId } from "@/lib/id"
import { documentsApi } from "@/services/api/documents"
import { isAbortError, toApiError } from "@/services/api/client"
import type { DocumentRecord, PublicConfig, UploadTask } from "@/types/document"

const MAX_CLIENT_BATCH = 20

function fileExtension(filename: string): string {
  const dot = filename.lastIndexOf(".")
  return dot >= 0 ? filename.slice(dot).toLowerCase() : ""
}

function validateFile(file: File, config: PublicConfig): string | null {
  const extension = fileExtension(file.name)
  if (!extension) return "File has no extension."
  const allowed = config.allowed_extensions.map((item) => item.toLowerCase())
  if (!allowed.includes(extension)) {
    return `Unsupported file type (${extension}). Allowed: ${allowed.join(", ")}.`
  }
  if (file.size <= 0) return "File is empty."
  if (file.size > config.max_upload_size_bytes) {
    return `File is ${formatBytes(file.size)}; the limit is ${config.max_upload_size_mb} MB.`
  }
  return null
}

function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : pluralForm}`
}

export function DocumentsProvider({ children }: { children: ReactNode }) {
  const { config } = useBackend()
  const { activeSessionId, sessions } = useSessions()
  const { toast } = useToast()

  const [docsBySession, setDocsBySession] = useState<Record<string, DocumentRecord[]>>({})
  const [loadingBySession, setLoadingBySession] = useState<Record<string, boolean>>({})
  const [loadedBySession, setLoadedBySession] = useState<Record<string, boolean>>({})
  const [errorBySession, setErrorBySession] = useState<Record<string, string | null>>({})
  const [tasksBySession, setTasksBySession] = useState<Record<string, UploadTask[]>>({})
  const [reindexingKeys, setReindexingKeys] = useState<Record<string, boolean>>({})

  const docsRef = useRef(docsBySession)
  docsRef.current = docsBySession
  const tasksRef = useRef(tasksBySession)
  tasksRef.current = tasksBySession
  const refreshControllers = useRef(new Map<string, AbortController>())
  const uploadControllers = useRef(new Map<string, { sessionId: string; controller: AbortController }>())

  const setTask = useCallback(
    (sessionId: string, taskId: string, patch: Partial<UploadTask>) => {
      setTasksBySession((prev) => {
        const list = prev[sessionId]
        if (!list) return prev
        return {
          ...prev,
          [sessionId]: list.map((task) => (task.id === taskId ? { ...task, ...patch } : task)),
        }
      })
    },
    [],
  )

  const dropWorkspaceState = useCallback((sessionId: string) => {
    const refreshController = refreshControllers.current.get(sessionId)
    if (refreshController) {
      refreshController.abort()
      refreshControllers.current.delete(sessionId)
    }
    for (const [taskId, entry] of uploadControllers.current.entries()) {
      if (entry.sessionId === sessionId) {
        entry.controller.abort()
        uploadControllers.current.delete(taskId)
      }
    }
    setDocsBySession((prev) => {
      if (!(sessionId in prev)) return prev
      const next = { ...prev }
      delete next[sessionId]
      return next
    })
    setLoadingBySession((prev) => {
      if (!(sessionId in prev)) return prev
      const next = { ...prev }
      delete next[sessionId]
      return next
    })
    setLoadedBySession((prev) => {
      if (!(sessionId in prev)) return prev
      const next = { ...prev }
      delete next[sessionId]
      return next
    })
    setErrorBySession((prev) => {
      if (!(sessionId in prev)) return prev
      const next = { ...prev }
      delete next[sessionId]
      return next
    })
    setTasksBySession((prev) => {
      if (!(sessionId in prev)) return prev
      const next = { ...prev }
      delete next[sessionId]
      return next
    })
    setReindexingKeys((prev) => {
      const next = { ...prev }
      for (const key of Object.keys(next)) {
        if (key.startsWith(`${sessionId}:`)) delete next[key]
      }
      return next
    })
  }, [])

  const refreshDocuments = useCallback(async (sessionId: string): Promise<boolean> => {
    const previous = refreshControllers.current.get(sessionId)
    if (previous) previous.abort()
    const controller = new AbortController()
    refreshControllers.current.set(sessionId, controller)
    setLoadingBySession((prev) => ({ ...prev, [sessionId]: true }))
    setErrorBySession((prev) => ({ ...prev, [sessionId]: null }))
    try {
      const data = await documentsApi.list(sessionId, { signal: controller.signal })
      if (controller.signal.aborted) return false
      setDocsBySession((prev) => ({ ...prev, [sessionId]: data.items }))
      setLoadedBySession((prev) => ({ ...prev, [sessionId]: true }))
      // Successful upload rows are replaced by the real backend document records.
      setTasksBySession((prev) => {
        const list = prev[sessionId]
        if (!list) return prev
        return { ...prev, [sessionId]: list.filter((task) => task.status !== "indexed") }
      })
      return true
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) return false
      setErrorBySession((prev) => ({ ...prev, [sessionId]: toApiError(error).message }))
      return false
    } finally {
      if (refreshControllers.current.get(sessionId) === controller) {
        refreshControllers.current.delete(sessionId)
      }
      setLoadingBySession((prev) =>
        sessionId in prev ? { ...prev, [sessionId]: false } : prev,
      )
    }
  }, [])

  useEffect(() => {
    void refreshDocuments(activeSessionId)
  }, [activeSessionId, refreshDocuments])

  useEffect(() => {
    const liveIds = new Set(sessions.map((session) => session.id))
    for (const sessionId of Object.keys(docsRef.current)) {
      if (!liveIds.has(sessionId)) dropWorkspaceState(sessionId)
    }
  }, [sessions, dropWorkspaceState])

  useEffect(() => {
    return () => {
      for (const controller of refreshControllers.current.values()) controller.abort()
      for (const entry of uploadControllers.current.values()) entry.controller.abort()
    }
  }, [])

  const uploadFiles = useCallback(
    async (sessionId: string, files: File[]): Promise<void> => {
      if (files.length === 0) return
      const now = Date.now()
      const entries: Array<{ taskId: string; file: File }> = []
      const newTasks: UploadTask[] = []
      let skipped = 0
      let firstSkipReason = ""

      files.forEach((file, index) => {
        const taskId = createId("upload")
        const validationError = validateFile(file, config)
        if (validationError) {
          skipped += 1
          firstSkipReason ||= `${file.name}: ${validationError}`
          newTasks.push({
            id: taskId,
            filename: file.name,
            sizeBytes: file.size,
            progress: 0,
            status: "failed",
            error: validationError,
            startedAt: now + index,
          })
          return
        }
        entries.push({ taskId, file })
        newTasks.push({
          id: taskId,
          filename: file.name,
          sizeBytes: file.size,
          progress: 0,
          status: "uploading",
          startedAt: now + index,
          file,
        })
      })

      setTasksBySession((prev) => ({
        ...prev,
        [sessionId]: [...(prev[sessionId] ?? []), ...newTasks],
      }))

      if (skipped > 0) {
        toast({
          tone: "error",
          title: `${plural(skipped, "file")} skipped`,
          description: firstSkipReason,
        })
      }
      if (entries.length === 0) return

      const batchSize = Math.max(1, Math.min(config.max_batch_files || MAX_CLIENT_BATCH, MAX_CLIENT_BATCH))
      let anyIndexed = false

      for (let start = 0; start < entries.length; start += batchSize) {
        const chunk = entries.slice(start, start + batchSize)
        const taskIds = chunk.map((entry) => entry.taskId)
        const controller = new AbortController()
        for (const taskId of taskIds) {
          uploadControllers.current.set(taskId, { sessionId, controller })
        }

        try {
          if (chunk.length === 1) {
            const entry = chunk[0]!
            setTask(sessionId, entry.taskId, { status: "uploading", progress: 0, error: undefined })
            const result = await documentsApi.upload(entry.file, sessionId, {
              signal: controller.signal,
              onProgress: (fraction) =>
                setTask(sessionId, entry.taskId, { progress: Math.round(fraction * 100) }),
              onUploadComplete: () =>
                setTask(sessionId, entry.taskId, { status: "processing", progress: 100 }),
            })
            const returnedWorkspace =
              typeof result.document.metadata.workspace_id === "string"
                ? result.document.metadata.workspace_id
                : undefined
            if (result.status === "duplicate" && returnedWorkspace !== sessionId) {
              const message =
                "An identical file already exists in another workspace and this backend deduplicates globally, so it was not added here."
              setTask(sessionId, entry.taskId, { status: "failed", error: message })
              toast({ tone: "error", title: `Upload failed: ${entry.file.name}`, description: message })
            } else {
              setTask(sessionId, entry.taskId, {
                status: "indexed",
                progress: 100,
                documentId: result.document.document_id,
              })
              anyIndexed = true
              toast({
                tone: "success",
                title: result.status === "duplicate" ? "Already in this workspace" : "Document indexed",
                description: `${result.document.filename} · ${plural(result.chunk_count, "chunk")}`,
              })
            }
          } else {
            const totalBytes = chunk.reduce((sum, entry) => sum + Math.max(entry.file.size, 1), 0)
            const onProgress = (fraction: number) => {
              const loadedBytes = fraction * totalBytes
              let cumulative = 0
              for (const entry of chunk) {
                const size = Math.max(entry.file.size, 1)
                const entryFraction = Math.max(0, Math.min(1, (loadedBytes - cumulative) / size))
                cumulative += size
                setTask(sessionId, entry.taskId, { progress: Math.round(entryFraction * 100) })
              }
            }
            const onUploadComplete = () => {
              for (const entry of chunk) {
                setTask(sessionId, entry.taskId, { status: "processing", progress: 100 })
              }
            }
            const result = await documentsApi.ingestBatch(
              chunk.map((entry) => entry.file),
              sessionId,
              { signal: controller.signal, onProgress, onUploadComplete },
            )
            let failedInBatch = 0
            chunk.forEach((entry, index) => {
              const item = result.items[index]
              if (!item || item.status === "failed") {
                failedInBatch += 1
                setTask(sessionId, entry.taskId, {
                  status: "failed",
                  error: item?.error?.message ?? "The backend did not return a result for this file.",
                })
                return
              }
              setTask(sessionId, entry.taskId, {
                status: "indexed",
                progress: 100,
                documentId: item.document_id ?? undefined,
              })
              anyIndexed = true
            })
            const readyCount = result.ingested + result.duplicates
            if (readyCount > 0) {
              toast({
                tone: "success",
                title: `${readyCount} of ${result.total} files ready to query`,
                description:
                  result.duplicates > 0
                    ? `${result.duplicates} already existed in this workspace.`
                    : undefined,
              })
            }
            if (failedInBatch > 0) {
              toast({
                tone: "error",
                title: `${plural(failedInBatch, "file")} failed to ingest`,
                description: "Read the error message in the upload list below.",
              })
            }
          }
        } catch (error) {
          if (!isAbortError(error) && !controller.signal.aborted) {
            const message = toApiError(error).message
            for (const entry of chunk) {
              setTask(sessionId, entry.taskId, { status: "failed", error: message })
            }
            toast({
              tone: "error",
              title:
                chunk.length === 1
                  ? `Upload failed: ${chunk[0]!.file.name}`
                  : `Upload failed for ${plural(chunk.length, "file")}`,
              description: message,
            })
          }
        } finally {
          for (const taskId of taskIds) uploadControllers.current.delete(taskId)
        }
      }

      if (anyIndexed) {
        const refreshed = await refreshDocuments(sessionId)
        if (!refreshed) {
          toast({
            tone: "error",
            title: "Documents were ingested, but the list could not refresh",
            description: "Use Refresh to load the latest documents.",
          })
        }
      }
    },
    [config, refreshDocuments, setTask, toast],
  )

  const dismissTask = useCallback((sessionId: string, taskId: string) => {
    setTasksBySession((prev) => {
      const list = prev[sessionId]
      if (!list) return prev
      const next = list.filter((task) => task.id !== taskId)
      return { ...prev, [sessionId]: next }
    })
  }, [])

  const retryTask = useCallback(
    async (sessionId: string, taskId: string) => {
      const task = (tasksRef.current[sessionId] ?? []).find((item) => item.id === taskId)
      if (!task?.file) return
      dismissTask(sessionId, taskId)
      await uploadFiles(sessionId, [task.file])
    },
    [dismissTask, uploadFiles],
  )

  const removeDocument = useCallback(
    async (sessionId: string, documentId: string): Promise<boolean> => {
      const filename = (docsRef.current[sessionId] ?? []).find(
        (doc) => doc.document_id === documentId,
      )?.filename
      try {
        await documentsApi.remove(documentId)
        setDocsBySession((prev) => {
          const list = prev[sessionId]
          if (!list) return prev
          return { ...prev, [sessionId]: list.filter((doc) => doc.document_id !== documentId) }
        })
        toast({
          tone: "success",
          title: "Document deleted",
          description: filename ? `${filename} was removed from this workspace.` : undefined,
        })
        return true
      } catch (error) {
        toast({
          tone: "error",
          title: "Could not delete document",
          description: toApiError(error).message,
        })
        return false
      }
    },
    [toast],
  )

  const reindexDocument = useCallback(
    async (sessionId: string, documentId: string): Promise<boolean> => {
      const key = `${sessionId}:${documentId}`
      const filename = (docsRef.current[sessionId] ?? []).find(
        (doc) => doc.document_id === documentId,
      )?.filename
      setReindexingKeys((prev) => ({ ...prev, [key]: true }))
      try {
        const result = await documentsApi.reindex(documentId)
        setDocsBySession((prev) => {
          const list = prev[sessionId]
          if (!list) return prev
          return {
            ...prev,
            [sessionId]: list.map((doc) =>
              doc.document_id === documentId ? result.document : doc,
            ),
          }
        })
        toast({
          tone: "success",
          title: "Document reindexed",
          description: `${filename ?? result.document.filename} · ${plural(result.chunk_count, "chunk")}`,
        })
        await refreshDocuments(sessionId)
        return true
      } catch (error) {
        toast({
          tone: "error",
          title: "Reindex failed",
          description: toApiError(error).message,
        })
        return false
      } finally {
        setReindexingKeys((prev) => {
          if (!(key in prev)) return prev
          const next = { ...prev }
          delete next[key]
          return next
        })
      }
    },
    [refreshDocuments, toast],
  )

  const purgeWorkspace = useCallback(
    async (sessionId: string): Promise<PurgeWorkspaceResult> => {
      let docs = docsRef.current[sessionId]
      if (!docs) {
        try {
          docs = (await documentsApi.list(sessionId)).items
        } catch {
          docs = undefined
        }
      }
      let deleted = 0
      let failed = 0
      if (!docs) {
        failed = 1
      } else {
        const results = await Promise.allSettled(
          docs.map((doc) => documentsApi.remove(doc.document_id)),
        )
        for (const result of results) {
          if (result.status === "fulfilled") deleted += 1
          else failed += 1
        }
      }
      dropWorkspaceState(sessionId)
      return { deleted, failed }
    },
    [dropWorkspaceState],
  )

  const value = useMemo<DocumentsContextValue>(
    () => ({
      docsBySession,
      loadingBySession,
      loadedBySession,
      errorBySession,
      tasksBySession,
      reindexingKeys,
      refreshDocuments,
      uploadFiles,
      removeDocument,
      reindexDocument,
      dismissTask,
      retryTask,
      purgeWorkspace,
    }),
    [
      docsBySession,
      loadingBySession,
      loadedBySession,
      errorBySession,
      tasksBySession,
      reindexingKeys,
      refreshDocuments,
      uploadFiles,
      removeDocument,
      reindexDocument,
      dismissTask,
      retryTask,
      purgeWorkspace,
    ],
  )

  return <DocumentsContext.Provider value={value}>{children}</DocumentsContext.Provider>
}
