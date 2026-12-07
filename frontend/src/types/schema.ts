/** Neo4j Schema 管理类型：与 app/schemas/schema_manage.py 对齐 */

export interface AttributeDef {
  attribute_name: string
  attribute_type: string
  required?: boolean
  description?: string | null
}

export interface EntityTypeResp {
  entity_type_id: string | null
  type_name: string
  type_code: string | null
  description?: string | null
  attributes?: AttributeDef[]
  status?: number
  source?: 'db' | 'neo4j'
}

export interface RelationTypeResp {
  relation_type_id: string | null
  relation_name: string
  relation_code: string | null
  from_type?: string | null
  to_type?: string | null
  description?: string | null
  status?: number
  source?: 'db' | 'neo4j'
}

export interface SchemaResp {
  entity_types: EntityTypeResp[]
  relation_types: RelationTypeResp[]
}

export interface EntityTypeCreateReq {
  type_name: string
  type_code: string
  description?: string | null
  attributes?: AttributeDef[]
}

export interface RelationTypeCreateReq {
  relation_name: string
  relation_code: string
  from_type: string
  to_type: string
  description?: string | null
}

export interface SchemaUpdateReq {
  type_name?: string | null
  type_code?: string | null
  description?: string | null
  attributes?: AttributeDef[] | null
  relation_name?: string | null
  relation_code?: string | null
  from_type?: string | null
  to_type?: string | null
}

export interface SchemaMappingReq {
  source_table: string
  source_field: string
  target_concept?: string | null
  target_property?: string | null
  mapping_rule?: string | null
}

export interface SchemaMappingItem {
  mapping_id: number
  source_table: string
  source_field: string
  target_concept?: string | null
  target_property?: string | null
  mapping_rule?: Record<string, unknown> | string | null
}

/** Schema 链路（抽取规则配置用） */

export interface LinkResp {
  link_id: number
  link_code: string
  link_name: string
  description?: string | null
  link_order: string[]
  status: number
  create_at?: string | null
  update_at?: string | null
}

export interface LinkConceptAttr {
  attribute_name: string
  attribute_type: string
  value_domain?: string | null
  edge_attributes?: string | null
}

export interface LinkConcept {
  type_code: string
  type_name: string
  description?: string | null
  attributes: LinkConceptAttr[]
}

export interface LinkDetailResp {
  link: LinkResp
  concepts: LinkConcept[]
}

export interface LinkCreateReq {
  link_code: string
  link_name: string
  link_order: string[]
  description?: string | null
}

export interface LinkUpdateReq {
  link_name?: string | null
  link_order?: string[] | null
  description?: string | null
  status?: number | null
}

export interface LinksResp {
  links: LinkResp[]
}
