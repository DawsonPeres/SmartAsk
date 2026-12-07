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
