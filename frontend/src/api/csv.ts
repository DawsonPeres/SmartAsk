/** CSV/JSON 导出接口：/knowledge/export/csv 系列 */
import { post, download } from './http'
import type { ExportFormat } from '@/types/common'

export interface CsvExportReq {
  export_type: 'entities' | 'relations' | 'slices'
  file_id?: string | null
  knowledge_id?: string | null
  format?: ExportFormat
}

export interface CsvExportResp {
  download_url: string
  file_name: string
  row_count: number
}

export function exportCsv(req: CsvExportReq) {
  return post<CsvExportResp>('/knowledge/export/csv', req)
}

export function downloadCsv(req: CsvExportReq) {
  return download('/knowledge/export/csv/download', undefined, req)
}
