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
// ---- Neo4j 图谱查询（多维度展示 + 双击下钻） ----
import type { Neo4jGraphData, Neo4jSearchResp } from '@/types/graph'

export function getNeo4jGraphByLink(linkCode: string, limit = 200) {
  return get<Neo4jGraphData>('/knowledge/graph/neo4j/by-link', { link_code: linkCode, limit })
}

export function searchNeo4jEntities(keyword: string, limit = 20) {
  return get<Neo4jSearchResp>('/knowledge/graph/neo4j/search', { keyword, limit })
}

export function getNeo4jGraphByEntity(entityId: string, depth = 1, limit = 200) {
  return get<Neo4jGraphData>('/knowledge/graph/neo4j/by-entity', { entity_id: entityId, depth, limit })
}

export function getNeo4jGraphByTask(fileId: string, limit = 200) {
  return get<Neo4jGraphData>('/knowledge/graph/neo4j/by-task', { file_id: fileId, limit })
}

export function expandNeo4jEntity(entityId: string, limit = 200) {
  return get<Neo4jGraphData>('/knowledge/graph/neo4j/expand', { entity_id: entityId, limit })
}

export function getConceptEntities(typeName: string, keyword?: string, page = 1, pageSize = 50) {
  return get<Neo4jSearchResp>('/knowledge/graph/neo4j/concept-entities', { type_name: typeName, keyword, page, page_size: pageSize })
}

export function getTaskEntities(fileId: string, keyword?: string, page = 1, pageSize = 50) {
  return get<Neo4jSearchResp & { file_name?: string | null }>('/knowledge/graph/neo4j/task-entities', { file_id: fileId, keyword, page, page_size: pageSize })
}
