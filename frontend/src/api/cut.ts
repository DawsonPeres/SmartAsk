/** 切分接口：/knowledge/{doc_id}/cut 系列 */
import { get, post, put, del } from './http'
import type { CutOverviewItem, CutSegmentResp, CutSegmentUpdateReq, ReviewApproveReq } from '@/types/cut'

export function getCutOverview(docId: string) {
  return get<CutOverviewItem[]>(`/knowledge/${docId}/cut/overview`)
}

export function getCutSegment(docId: string, segmentsId: string) {
  return get<CutSegmentResp>(`/knowledge/${docId}/cut/segments/${segmentsId}`)
}

export function updateCutSegment(docId: string, segmentsId: string, data: CutSegmentUpdateReq) {
  return put<CutSegmentResp>(`/knowledge/${docId}/cut/segments/${segmentsId}`, data)
}

export function deleteCutSegment(docId: string, segmentId: string) {
  return del<{ deleted: boolean; segment_id: string }>(`/knowledge/${docId}/cut/segments/${segmentId}`)
}

export function reSplitSegments(docId: string) {
  return post<CutSegmentResp[]>(`/knowledge/${docId}/cut/segments/re-split`)
}

export function approveCut(docId: string, data: ReviewApproveReq) {
  return post<Record<string, unknown>>(`/knowledge/${docId}/cut/segments/review/approve`, data)
}

export function addCutSegment(docId: string, data: { content: string; title?: string | null }) {
  return post<CutSegmentResp>(`/knowledge/${docId}/cut/segments`, data)
}

export function embedCutSegment(docId: string, segmentsId: string) {
  return post<{ embedded: boolean; segment_id: string; file_id: string }>(`/knowledge/${docId}/cut/segments/${segmentsId}/embed`)
}
