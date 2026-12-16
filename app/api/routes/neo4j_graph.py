"""Neo4j 图谱查询转发路由：/knowledge/graph/neo4j 系列。

服务契约：Neo4jGraphService（neo4j_graph_service.Neo4jGraphService，无参构造，返回 dict）：
    graph_by_link(link_code, limit) -> {entities, relations, link_name}
    search_entities(keyword, limit) -> {items, total}
    graph_by_entity(entity_id, depth, limit) -> {entities, relations}
    graph_by_task(file_id, limit) -> {entities, relations, file_name}
    expand_entity(entity_id, limit) -> {entities, relations}
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body

from app.core.response import ApiResponse
from app.services.neo4j_graph_service import Neo4jGraphService

router = APIRouter(prefix="/knowledge/graph/neo4j", tags=["Neo4j 图谱查询"])


def _service() -> Neo4jGraphService:
    """Neo4j 图谱查询服务实例（无参构造）。"""
    return Neo4jGraphService()


@router.get("/by-link", response_model=ApiResponse[dict])
def graph_by_link(
    link_code: str,
    limit: int = 200,
) -> ApiResponse[dict]:
    """按 schema 链路查询实例子图。"""
    return ApiResponse.ok(_service().graph_by_link(link_code, limit=limit))


@router.get("/search", response_model=ApiResponse[dict])
def search_entities(
    keyword: str,
    limit: int = 20,
) -> ApiResponse[dict]:
    """在 Neo4j 中按名称搜索实体。"""
    return ApiResponse.ok(_service().search_entities(keyword, limit=limit))


@router.get("/concept-entities", response_model=ApiResponse[dict])
def concept_entities(
    type_name: str,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> ApiResponse[dict]:
    """按概念（类型标签）查询实体列表，支持名称搜索。"""
    return ApiResponse.ok(
        _service().list_entities_by_concept(
            type_name=type_name,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/task-entities", response_model=ApiResponse[dict])
def task_entities(
    file_id: str,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> ApiResponse[dict]:
    """按抽取任务（文件）查询实体列表，支持名称搜索。"""
    return ApiResponse.ok(
        _service().list_entities_by_task(
            file_id=file_id,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/by-entity", response_model=ApiResponse[dict])
def graph_by_entity(
    entity_id: str,
    depth: int = 1,
    limit: int = 200,
) -> ApiResponse[dict]:
    """按实体查询邻域子图。"""
    return ApiResponse.ok(_service().graph_by_entity(entity_id, depth=depth, limit=limit))


@router.get("/by-task", response_model=ApiResponse[dict])
def graph_by_task(
    file_id: str,
    limit: int = 200,
) -> ApiResponse[dict]:
    """按抽取任务（文件）查询子图（source_doc_id 过滤）。"""
    return ApiResponse.ok(_service().graph_by_task(file_id, limit=limit))


@router.get("/expand", response_model=ApiResponse[dict])
def expand_entity(
    entity_id: str,
    limit: int = 200,
) -> ApiResponse[dict]:
    """双击下钻：返回指定实体 1 跳邻域（增量）。"""
    return ApiResponse.ok(_service().expand_entity(entity_id, limit=limit))


@router.get("/entities/{entity_id}", response_model=ApiResponse[dict])
def get_entity_detail(
    entity_id: str,
) -> ApiResponse[dict]:
    """实体详情（节点属性 + 1 跳关系），供编辑面板。"""
    return ApiResponse.ok(_service().get_entity_detail(entity_id))


@router.put("/entities/{entity_id}", response_model=ApiResponse[dict])
def update_entity_node(
    entity_id: str,
    name: Annotated[str | None, Body(embed=True)] = None,
    props: Annotated[dict | None, Body(embed=True)] = None,
) -> ApiResponse[dict]:
    """修改实体名称与属性。"""
    return ApiResponse.ok(_service().update_entity_node(entity_id, name=name, props=props))


@router.delete("/entities/{entity_id}", response_model=ApiResponse[dict])
def delete_entity_node(
    entity_id: str,
) -> ApiResponse[dict]:
    """删除实体及其所有关系（DETACH DELETE）。"""
    return ApiResponse.ok(_service().delete_entity_node(entity_id))


@router.post("/entities/{from_id}/relations", response_model=ApiResponse[dict])
def create_entity_relation(
    from_id: str,
    relation: Annotated[str, Body(embed=True)],
    to: Annotated[str, Body(embed=True)],
) -> ApiResponse[dict]:
    """添加关系（from 实体 → relation → to 实体）。"""
    return ApiResponse.ok(_service().create_relation(from_id, relation, to))


@router.delete("/relations/{relation_element_id}", response_model=ApiResponse[dict])
def delete_entity_relation(
    relation_element_id: str,
) -> ApiResponse[dict]:
    """删除关系（按 elementId）。"""
    return ApiResponse.ok(_service().delete_relation(relation_element_id))
