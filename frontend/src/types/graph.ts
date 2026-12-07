/** 知识图谱类型：与 app/schemas/graph.py 对齐 */

export interface EntitySearchReq {
  entities: string[]
  depth: number
  top_k: number
}

export interface TripleItem {
  from: string
  relation: string
  to: string
  from_id?: string
  to_id?: string
  source?: string
}

export interface EntitySearchResp {
  triples: TripleItem[]
  total: number
  entities: string[]
}

export interface VectorSearchReq {
  question: string
  entity_list: string[]
  top_k: number
}

export interface ChunkItem {
  chunk_id: string
  content: string
  score: number
  doc_id?: string | null
  page?: number | null
}

export interface VectorSearchResp {
  chunks: ChunkItem[]
  total: number
}

export interface RerankReq {
  query: string
  documents: string[]
  top_k: number
}

export interface RerankResultItem {
  index: number
  text: string
  score: number
}

export interface RerankResp {
  results: RerankResultItem[]
  total: number
}

export interface KnowledgeBaseItem {
  id: number
  name: string
  description?: string | null
  status?: number
}

import type { EntityAttributeItem } from '@/types/extraction'

export interface GraphEntityNode {
  entity_id: string
  entity_name: string
  tag?: string | null
  type?: string | null
  synonyms?: string[]
  desc?: string | null
  fragment?: string | null
  attributes?: EntityAttributeItem[]
}

export interface GraphRelationEdge {
  relation_id: string
  from: string
  from_name?: string | null
  relation: string
  to: string
  to_name?: string | null
}

export interface GraphResp {
  entities: GraphEntityNode[]
  relations: GraphRelationEdge[]
}

export interface EntityGraphData {
  entities: GraphEntityNode[]
  relations: GraphRelationEdge[]
}

/** 用于前端可视化渲染的节点结构 */
export interface GraphViewNode {
  id: string
  label: string
  tag?: string | null
  entity: GraphEntityNode
}

export interface GraphViewEdge {
  id: string
  source: string
  target: string
  label: string
}

/** 实例关系预览：与后端 /knowledge/relations/preview 对齐 */
export interface RelationPreviewItem {
  from_id: string
  from_name: string
  from_type: string | null
  relation: string
  to_id: string
  to_name: string
  to_type: string | null
  source_doc_id?: string | null
}

export interface RelationPreviewStats {
  items: { rel_type: string; count: number }[]
  total: number
}

export interface RelationPreviewParams {
  rel_type?: string | null
  from_type?: string | null
  to_type?: string | null
  keyword?: string | null
  page?: number
  page_size?: number
}

export interface RelationPreviewResp {
  items: RelationPreviewItem[]
  total: number
  page: number
  page_size: number
}

/** Neo4j 图谱查询（多维度展示 + 双击下钻）类型 */

export interface Neo4jNode {
  id: string
  name: string
  labels: string[]
  type?: string | null
  props?: Record<string, unknown>
}

export interface Neo4jRel {
  id: string
  from: string
  relation: string
  to: string
  source_doc_id?: string | null
}

export interface Neo4jGraphData {
  entities: Neo4jNode[]
  relations: Neo4jRel[]
  link_name?: string | null
  file_name?: string | null
}

export interface Neo4jSearchResp {
  items: Neo4jNode[]
  total: number
}
