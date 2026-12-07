/** 通用类型：与后端 app/core/response.py 与 schemas/common.py 对齐 */

export interface ApiResponse<T = unknown> {
  code: number
  data: T | null
  message: string
}

export interface PageData<T = unknown> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface PageReq {
  page?: number
  page_size?: number
}

export type ExportFormat = 'csv' | 'json'

/** 文件处理状态（app/core/constants.py FileStatus） */
export const FILE_STATUS = {
  UPLOADING: 'uploading',
  SLICING: 'slicing',
  EXTRACTING: 'extracting',
  IMPORTING: 'importing',
  DONE: 'done',
  FAILED: 'failed'
} as const
export type FileStatus = typeof FILE_STATUS[keyof typeof FILE_STATUS]

/** 审核状态（ReviewStatus） */
export const REVIEW_STATUS = {
  PENDING: 'pending',
  APPROVED: 'approved',
  REJECTED: 'rejected'
} as const
export type ReviewStatus = typeof REVIEW_STATUS[keyof typeof REVIEW_STATUS]

/** 文件类型（FileType） */
export const FILE_TYPE = {
  DOCX: 'docx',
  PDF: 'pdf',
  IMAGE: 'image'
} as const
export type FileType = typeof FILE_TYPE[keyof typeof FILE_TYPE]

export interface StatusTagOption {
  label: string
  type: 'primary' | 'success' | 'warning' | 'danger' | 'info'
}
