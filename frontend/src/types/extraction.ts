/** 抽取类型：与 app/schemas/extraction.py 对齐 */
import type { ReviewStatus } from './common'

export interface EntityItem {
  entity_id: string
  entity_name: string
  tag: string
  synonyms: string[]
  desc?: string | null
  img_url?: string | null
  video_url?: string | null
  fragment?: string | null
  disambiguation?: string | null
  conflict_status?: string | null
  conflict_with?: string | null
}

export interface EntityDetailResp {
  entity_id: string
  name: string
  tag: string
  desc?: string | null
  synonyms: string[]
  attributes?: EntityAttributeItem[]
  concept_id?: string | null
  concept_name?: string | null
  fragment?: string | null
  review_status?: ReviewStatus
  disambiguation?: string | null
  conflict_status?: string | null
  conflict_with?: string | null
  relations?: RelationItem[]
}

export interface EntityAttributeItem {
  name: string
  value: string
  type?: string | null
}

export interface EntityCreateReq {
  concept: string
  entity_name: string
  fragment: string
  synonyms: string[]
  desc?: string | null
  tag: string
}

export interface EntityUpdateReq {
  entity_name?: string | null
  tag?: string | null
  img_url?: string | null
  video_url?: string | null
  desc?: string | null
  synonyms?: string[] | null
  fragment?: string | null
}

export interface RelationItem {
  relation_id: string
  relation_from?: string | null
  relation_from_name?: string | null
  relation_to?: string | null
  relation_to_name?: string | null
  relation_type?: string | null
  relation_name?: string | null
  relation?: string | null
  from?: string | null
  to?: string | null
}

export interface ConflictItem {
  exist: string
  new: string
}

export interface SummaryResp {
  basic: string
  entity: string
  abstract: string
}

export interface ConceptResp {
  concept_id: string
  concept_name: string
}

export interface PendingExportCountResp {
  entity_count: number
  relation_count: number
  attribute_count: number
  total: number
}
