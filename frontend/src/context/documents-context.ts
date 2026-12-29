import { createContext, useContext } from "react"

import type { DocumentRecord, UploadTask } from "@/types/document"

export interface PurgeWorkspaceResult {
  deleted: number
  failed: number
}

export interface DocumentsContextValue {
  docsBySession: Record<string, DocumentRecord[]>
  loadingBySession: Record<string, boolean>
  loadedBySession: Record<string, boolean>
  errorBySession: Record<string, string | null>
  tasksBySession: Record<string, UploadTask[]>
  reindexingKeys: Record<string, boolean>
  refreshDocuments: (sessionId: string) => Promise<boolean>
  uploadFiles: (sessionId: string, files: File[]) => Promise<void>
  removeDocument: (sessionId: string, documentId: string) => Promise<boolean>
  reindexDocument: (sessionId: string, documentId: string) => Promise<boolean>
  dismissTask: (sessionId: string, taskId: string) => void
  retryTask: (sessionId: string, taskId: string) => Promise<void>
  purgeWorkspace: (sessionId: string) => Promise<PurgeWorkspaceResult>
}

export const DocumentsContext = createContext<DocumentsContextValue | null>(null)

export function useDocumentsContext(): DocumentsContextValue {
  const context = useContext(DocumentsContext)
  if (!context) throw new Error("useDocuments must be used inside DocumentsProvider")
  return context
}
