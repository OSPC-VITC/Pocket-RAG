import { useCallback } from "react"

import { useDocumentsContext } from "@/context/documents-context"
import { useSessions } from "@/context/session-context"
import type { DocumentRecord, UploadTask } from "@/types/document"

const EMPTY_DOCUMENTS: DocumentRecord[] = []
const EMPTY_TASKS: UploadTask[] = []

export function useDocuments(sessionId?: string) {
  const context = useDocumentsContext()
  const sessions = useSessions()
  const id = sessionId ?? sessions.activeSessionId

  const uploadFiles = useCallback(
    (files: File[]) => context.uploadFiles(id, files),
    [context, id],
  )
  const refreshDocuments = useCallback(
    () => context.refreshDocuments(id),
    [context, id],
  )
  const removeDocument = useCallback(
    (documentId: string) => context.removeDocument(id, documentId),
    [context, id],
  )
  const reindexDocument = useCallback(
    (documentId: string) => context.reindexDocument(id, documentId),
    [context, id],
  )
  const dismissTask = useCallback(
    (taskId: string) => context.dismissTask(id, taskId),
    [context, id],
  )
  const retryTask = useCallback(
    (taskId: string) => context.retryTask(id, taskId),
    [context, id],
  )
  const isReindexing = useCallback(
    (documentId: string) => context.reindexingKeys[`${id}:${documentId}`] === true,
    [context, id],
  )

  return {
    sessionId: id,
    documents: context.docsBySession[id] ?? EMPTY_DOCUMENTS,
    tasks: context.tasksBySession[id] ?? EMPTY_TASKS,
    loading: context.loadingBySession[id] === true,
    loaded: context.loadedBySession[id] === true,
    error: context.errorBySession[id] ?? null,
    uploadFiles,
    refreshDocuments,
    removeDocument,
    reindexDocument,
    dismissTask,
    retryTask,
    isReindexing,
  }
}
