/** Schema 管理接口：/knowledge/schema 系列 */
import { get, post, put, del } from './http'
import type { PageData } from '@/types/common'
import type {
  EntityTypeCreateReq,
  EntityTypeResp,
  RelationTypeCreateReq,
  RelationTypeResp,
  SchemaMappingItem,
  SchemaMappingReq,
  SchemaResp,
  SchemaUpdateReq,
} from '@/types/schema'

export function getSchema() {
  return get<SchemaResp>('/knowledge/schema')
}

export function createEntityType(data: EntityTypeCreateReq) {
  return post<EntityTypeResp>('/knowledge/schema/entity-type', data)
}

export function updateEntityType(id: number, data: SchemaUpdateReq) {
  return put<EntityTypeResp>(`/knowledge/schema/entity-type/${id}`, data)
}

export function deleteEntityType(id: number) {
  return del<Record<string, unknown>>(`/knowledge/schema/entity-type/${id}`)
}

export function createRelationType(data: RelationTypeCreateReq) {
  return post<RelationTypeResp>('/knowledge/schema/relation-type', data)
}

export function updateRelationType(id: number, data: SchemaUpdateReq) {
  return put<RelationTypeResp>(`/knowledge/schema/relation-type/${id}`, data)
}

export function deleteRelationType(id: number) {
  return del<Record<string, unknown>>(`/knowledge/schema/relation-type/${id}`)
}

export function listMappings(page = 1, pageSize = 100) {
  return get<PageData<SchemaMappingItem>>('/knowledge/schema/mappings', { page, page_size: pageSize })
}

export function createMapping(data: SchemaMappingReq) {
  return post<SchemaMappingItem>('/knowledge/schema/mapping', data)
}

export function migrateSchema(migrationScript = '') {
  return post<Record<string, unknown>>('/knowledge/schema/migrate', { migration_script: migrationScript })
}
