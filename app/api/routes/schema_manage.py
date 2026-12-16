"""图谱 Schema 路由：/knowledge/schema 系列。

服务契约：Neo4jSchemaService（neo4j_schema_service.Neo4jSchemaService，无参构造，返回 dict）：
    list_types() -> {"entity_types": [...], "relation_types": [...]}
    create_entity_type(type_name, type_code, description=None, attributes=None) -> dict
    update_entity_type(type_id: int, ...) -> dict
    delete_entity_type(type_id: int) -> dict
    create_relation_type(relation_name, relation_code, from_type, to_type, description=None) -> dict
    update_relation_type(type_id: int, ...) -> dict
    delete_relation_type(type_id: int) -> dict
    create_mapping(source_table, source_field, target_concept=None, target_property=None, mapping_rule=None) -> dict
    list_mappings() -> {"items": [...], "total": int}
    migrate(migration_script: str) -> dict
    apply_rename(old, new, kind) -> dict
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.schema_manage import (
    EntityTypeCreateReq,
    LinkCreateReq,
    LinkDetailResp,
    LinkResp,
    LinkUpdateReq,
    RelationTypeCreateReq,
    SchemaMappingReq,
    SchemaUpdateReq,
)
from app.services.neo4j_schema_service import Neo4jSchemaService
from app.services.schema_link_service import SchemaLinkService

router = APIRouter(prefix="/knowledge/schema", tags=["图谱 Schema 管理"])


@router.get("", response_model=ApiResponse[dict])
def get_schema() -> ApiResponse[dict]:
    """查询实体/关系类型全量 Schema。"""
    return ApiResponse.ok(Neo4jSchemaService().list_types())


@router.post("/entity-type", response_model=ApiResponse[dict])
def create_entity_type(
    req: EntityTypeCreateReq,
) -> ApiResponse[dict]:
    """新增实体类型。"""
    return ApiResponse.ok(
        Neo4jSchemaService().create_entity_type(
            type_name=req.type_name,
            type_code=req.type_code,
            description=req.description,
            attributes=[a.model_dump() for a in req.attributes] if req.attributes else None,
        )
    )


@router.put("/entity-type/{entity_type_id}", response_model=ApiResponse[dict])
def update_entity_type(
    entity_type_id: int,
    req: SchemaUpdateReq,
) -> ApiResponse[dict]:
    """更新实体类型。"""
    return ApiResponse.ok(
        Neo4jSchemaService().update_entity_type(
            type_id=entity_type_id,
            type_name=req.type_name,
            type_code=req.type_code,
            description=req.description,
            attributes=[a.model_dump() for a in req.attributes] if req.attributes is not None else None,
        )
    )


@router.delete("/entity-type/{entity_type_id}", response_model=ApiResponse[dict])
def delete_entity_type(
    entity_type_id: int,
) -> ApiResponse[dict]:
    """删除实体类型。"""
    return ApiResponse.ok(Neo4jSchemaService().delete_entity_type(entity_type_id))


@router.post("/relation-type", response_model=ApiResponse[dict])
def create_relation_type(
    req: RelationTypeCreateReq,
) -> ApiResponse[dict]:
    """新增关系类型。"""
    return ApiResponse.ok(
        Neo4jSchemaService().create_relation_type(
            relation_name=req.relation_name,
            relation_code=req.relation_code,
            from_type=req.from_type,
            to_type=req.to_type,
            description=req.description,
        )
    )


@router.put("/relation-type/{relation_type_id}", response_model=ApiResponse[dict])
def update_relation_type(
    relation_type_id: int,
    req: SchemaUpdateReq,
) -> ApiResponse[dict]:
    """更新关系类型。"""
    return ApiResponse.ok(
        Neo4jSchemaService().update_relation_type(
            type_id=relation_type_id,
            relation_name=req.relation_name,
            relation_code=req.relation_code,
            from_type=req.from_type,
            to_type=req.to_type,
            description=req.description,
        )
    )


@router.delete("/relation-type/{relation_type_id}", response_model=ApiResponse[dict])
def delete_relation_type(
    relation_type_id: int,
) -> ApiResponse[dict]:
    """删除关系类型。"""
    return ApiResponse.ok(Neo4jSchemaService().delete_relation_type(relation_type_id))


@router.post("/mapping", response_model=ApiResponse[dict])
def create_mapping(
    req: SchemaMappingReq,
) -> ApiResponse[dict]:
    """新增 Schema 映射规则。"""
    return ApiResponse.ok(
        Neo4jSchemaService().create_mapping(
            source_table=req.source_table,
            source_field=req.source_field,
            target_concept=req.target_concept,
            target_property=req.target_property,
            mapping_rule=req.mapping_rule,
        )
    )


@router.get("/mappings", response_model=ApiResponse[PageData[dict]])
def list_mappings(
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[dict]]:
    """映射规则列表（分页）。"""
    result = Neo4jSchemaService().list_mappings()
    items = result.get("items", [])
    total = result.get("total", len(items))
    # 简单分页（服务未分页时在此截取）
    start = (page_req.page - 1) * page_req.page_size
    page_items = items[start:start + page_req.page_size]
    return ApiResponse.ok(
        PageData(items=page_items, total=total, page=page_req.page, page_size=page_req.page_size)
    )


@router.post("/migrate", response_model=ApiResponse[dict])
def migrate_schema(
    migration_script: Annotated[str, Body(embed=True)] = "",
) -> ApiResponse[dict]:
    """执行 Schema 迁移（传入 V 前缀脚本名，为空则执行默认迁移）。"""
    return ApiResponse.ok(Neo4jSchemaService().migrate(migration_script))


@router.post("/sync-neo4j", response_model=ApiResponse[dict])
def sync_schema_to_neo4j() -> ApiResponse[dict]:
    """全量同步 schema 实体类型/关系类型到 Neo4j SchemaMeta 节点（幂等）。"""
    return ApiResponse.ok(Neo4jSchemaService().sync_all_to_neo4j())


# ---------------------------------------------------------------------------
# Schema 链路（抽取规则配置用）
# ---------------------------------------------------------------------------

def _link_service() -> SchemaLinkService:
    """链路服务实例（无参构造）。"""
    return SchemaLinkService()


@router.get("/links", response_model=ApiResponse[dict])
def list_links() -> ApiResponse[dict]:
    """查询全部启用链路（含 link_order 概念编码列表）。"""
    return ApiResponse.ok(_link_service().list_links())


@router.get("/links/{link_code}", response_model=ApiResponse[LinkDetailResp])
def get_link_detail(
    link_code: str,
) -> ApiResponse[LinkDetailResp]:
    """链路详情：链路信息 + 有序概念列表（每个概念含其属性定义）。"""
    return ApiResponse.ok(_link_service().get_link_detail(link_code))


@router.post("/links", response_model=ApiResponse[LinkResp])
def create_link(
    req: LinkCreateReq,
) -> ApiResponse[LinkResp]:
    """新增 schema 链路。"""
    return ApiResponse.ok(
        _link_service().create_link(
            link_code=req.link_code,
            link_name=req.link_name,
            link_order=req.link_order,
            description=req.description,
        )
    )


@router.put("/links/{link_code}", response_model=ApiResponse[LinkResp])
def update_link(
    link_code: str,
    req: LinkUpdateReq,
) -> ApiResponse[LinkResp]:
    """更新 schema 链路。"""
    return ApiResponse.ok(
        _link_service().update_link(
            link_code=link_code,
            link_name=req.link_name,
            link_order=req.link_order,
            description=req.description,
            status=req.status,
        )
    )


@router.delete("/links/{link_code}", response_model=ApiResponse[dict])
def delete_link(
    link_code: str,
) -> ApiResponse[dict]:
    """删除 schema 链路（逻辑删除）。"""
    return ApiResponse.ok(_link_service().delete_link(link_code))