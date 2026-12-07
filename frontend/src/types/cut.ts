/** 切分类型：与 app/schemas/cut.py 对齐 */

export interface CutOverviewItem {
  sort_id: number
  segments_id: string
  title: string
}

export interface CutSegmentResp {
  doc_id: string
  segments_id: string
  segments_content: string
  page?: number | null
  abstract?: string | null
  keyword?: string[] | null
}

export interface CutSegmentUpdateReq {
  content?: string | null
  abstract?: string | null
  keywords?: string[] | null
}

export interface ReviewApproveReq {
  audit: 0 | 1
  reason?: string
}
