/** 文件接口：/knowledge/file 与 /knowledge/documents 系列 */
import { get, post, put, del, upload, download } from './http'
import type { PageData } from '@/types/common'
import type { FileDetailResp, FileListResp, FileUploadResp } from '@/types/file'

export interface FileListParams {
  page?: number
  page_size?: number
  directory_id?: string | null
  keyword?: string | null
  file_type?: string | null
}

export function listFiles(params: FileListParams = {}) {
  return get<PageData<FileListResp>>('/knowledge/file/list', params as Record<string, unknown>)
}

export function getFile(fileId: string) {
  return get<FileDetailResp>(`/knowledge/file/${fileId}`)
}

export function uploadFile(file: File, directoryId?: string | null) {
  const fd = new FormData()
  fd.append('file', file)
  if (directoryId) fd.append('directory_id', directoryId)
  return upload<FileUploadResp>('/knowledge/file/upload', fd)
}

export function batchUploadFiles(files: File[], directoryId?: string | null) {
  const fd = new FormData()
  files.forEach((f) => fd.append('files', f))
  if (directoryId) fd.append('directory_id', directoryId)
  return upload<FileUploadResp[]>('/knowledge/file/batch-upload', fd)
}

export function deleteFiles(fileIds: string[]) {
  return del<null>('/knowledge/file', { file_ids: fileIds } as Record<string, unknown>)
}

export function updateFileStatus(fileId: string, status: string, reason?: string) {
  const fd = new FormData()
  fd.append('status', status)
  if (reason) fd.append('reason', reason)
  return post<FileDetailResp>(`/knowledge/file/${fileId}`, fd, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function downloadFile(fileId: string) {
  return download(`/knowledge/file/download/${fileId}`)
}

// ---- 文档别名路由 ----
export function listDocuments(params: { page?: number; page_size?: number; keyword?: string | null; file_type?: string | null }) {
  return get<PageData<FileListResp>>('/knowledge/documents', params as Record<string, unknown>)
}

export function uploadDocument(file: File, directoryId?: string | null) {
  const fd = new FormData()
  fd.append('file', file)
  if (directoryId) fd.append('directory_id', directoryId)
  return upload<FileUploadResp>('/knowledge/documents/upload', fd)
}

export function deleteDocument(docId: string) {
  return del<null>(`/knowledge/documents/${docId}`)
}
