/** 知识图谱接口：/knowledge 与 /documents/{docId}/entity-links */
import { get, post } from './http'
import type { PageData } from '@/types/common'
import type {
  EntityGraphData,
  RelationPreviewItem,
  RelationPreviewParams,
  RelationPreviewResp,
  RelationPreviewStats,
  EntitySearchReq,
  EntitySearchResp,
  GraphEntityNode,
  GraphResp,
  KnowledgeBaseItem,
  RerankReq,
  RerankResp,
  VectorSearchReq,
  VectorSearchResp,
} from '@/types/graph'

export function listKnowledge(page = 1, pageSize = 100) {
  return get<PageData<KnowledgeBaseItem>>('/knowledge', { page, page_size: pageSize })
}

export function createKnowledge(name: string, description?: string) {
  return post<KnowledgeBaseItem>('/knowledge', { name, description })
}

export function listEntities(knowledgeId: string, page = 1, pageSize = 50) {
  return get<PageData<GraphEntityNode>>(`/knowledge/${knowledgeId}/entities`, { page, page_size: pageSize })
}

export function getEntity(knowledgeId: string, entityId: string) {
  return get<GraphEntityNode>(`/knowledge/${knowledgeId}/entities/${entityId}`)
}

export function getEntityGraph(knowledgeId: string, entityId: string, depth = 2) {
  return get<EntityGraphData>(`/knowledge/${knowledgeId}/entities/${entityId}/graph`, { depth })
}

export function searchEntities(knowledgeId: string, req: EntitySearchReq) {
  return post<EntitySearchResp>(`/knowledge/${knowledgeId}/entities/search`, req)
}

export function vectorSearch(knowledgeId: string, req: VectorSearchReq) {
  return post<VectorSearchResp>(`/knowledge/${knowledgeId}/vector/search`, req)
}

export function rerank(knowledgeId: string, req: RerankReq) {
  return post<RerankResp>(`/knowledge/${knowledgeId}/rerank`, req)
}

export function getGraphByKnowledge(knowledgeId: number | string) {
  return post<GraphResp>('/knowledge/graph/query', { knowledge_id: knowledgeId })
}

export function getRelationPreviewStats(entityType?: string) {
  return get<RelationPreviewStats>('/knowledge/relations/preview/stats', { entity_type: entityType })
}

export function getRelationPreview(params: RelationPreviewParams) {
  return get<RelationPreviewResp>('/knowledge/relations/preview', params as Record<string, unknown>)
}