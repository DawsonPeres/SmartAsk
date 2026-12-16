/** 抽取接口：/knowledge/{doc_id}/extraction 系列 */
import { get, post, put, del } from './http'
import type { PageData } from '@/types/common'
import type {
  ConceptResp,
  ConflictItem,
  EntityCreateReq,
  EntityDetailResp,
  EntityItem,
  EntityUpdateReq,
  PendingExportCountResp,
  RelationItem,
  SummaryResp,
} from '@/types/extraction'
import type { ReviewApproveReq } from '@/types/cut'

export function getExtractionSummary(docId: string) {
  return get<SummaryResp>(`/knowledge/${docId}/extraction/summary`)
}

export function getExtractionConcepts(docId: string) {
  return get<ConceptResp[]>(`/knowledge/${docId}/extraction/concept`)
}

export function listEntities(docId: string, page = 1, pageSize = 20) {
  return get<PageData<EntityItem>>(`/knowledge/${docId}/extraction/entities`, { page, page_size: pageSize })
}

export function getEntityDetail(docId: string, entityId: string) {
  return get<EntityDetailResp>(`/knowledge/${docId}/extraction/entities/${entityId}`)
}

export function createEntity(docId: string, data: EntityCreateReq) {
  return post<EntityDetailResp>(`/knowledge/${docId}/extraction/entities`, data)
}

export function updateEntity(docId: string, entityId: string, data: EntityUpdateReq) {
  return put<EntityDetailResp>(`/knowledge/${docId}/extraction/entities/${entityId}`, data)
}

export function deleteEntity(docId: string, entityId: string) {
  return del<{ deleted: boolean; entity_id: string }>(`/knowledge/${docId}/extraction/entities/${entityId}`)
}

export function listRelations(docId: string, page = 1, pageSize = 20) {
  return get<PageData<RelationItem>>(`/knowledge/${docId}/extraction/relations`, { page, page_size: pageSize })
}

export function updateRelation(docId: string, relationId: string, data: { from?: string; relation?: string; to?: string }) {
  return put<Record<string, unknown>>(`/knowledge/${docId}/extraction/relations/${relationId}`, data)
}

export function deleteRelation(docId: string, relationId: string) {
  return del<{ deleted: boolean; relation_id: string }>(`/knowledge/${docId}/extraction/relations/${relationId}`)
}

export function getConflicts(docId: string) {
  return get<ConflictItem[]>(`/knowledge/${docId}/extraction/conflicts`)
}

export function judgmentConflict(docId: string, entityName: string, tag?: string) {
  return post<Record<string, unknown>>(`/knowledge/${docId}/extraction/judgment-conflict`, { entity_name: entityName, tag })
}

export function approveExtraction(docId: string, data: ReviewApproveReq) {
  return post<Record<string, unknown>>(`/knowledge/${docId}/extraction/review/approve`, data)
}

export function reExtraction(docId: string) {
  return post<Record<string, unknown>>(`/knowledge/${docId}/extraction/re-extraction`)
}

export function getPendingExportCount(docId: string) {
  return get<PendingExportCountResp>(`/knowledge/${docId}/extraction/export/pending/count`)
}

export function linkEntities(docId: string, entityIds: string[]) {
  return post<Record<string, unknown>>(`/documents/${docId}/entity-links`, { entity_ids: entityIds })
}

export function getConflictsV2(docId: string) {
  return get<{ entity_id: string; entity_name: string; disambiguation?: string | null; conflict_with?: string | null; tag?: string | null }[]>(`/knowledge/${docId}/extraction/conflicts-v2`)
}

export function resolveConflict(docId: string, entityId: string, action: 'merge' | 'delete') {
  return post<{ entity_id: string; action: string; conflict_status: string }>(`/knowledge/${docId}/extraction/conflicts/${entityId}/resolve`, { action })
}

export function updateEntityAttributes(docId: string, entityId: string, attributes: { name: string; value: string; type?: string | null }[]) {
  return put<EntityDetailResp>(`/knowledge/${docId}/extraction/entities/${entityId}/attributes`, { attributes })
}
