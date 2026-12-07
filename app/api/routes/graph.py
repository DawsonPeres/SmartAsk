"""图谱路由：/knowledge 与 /documents/{docId}/entity-links 系列。

服务契约（全部无参构造，内部自取会话，返回 dict）：
- GraphImportService（graph_import_service.GraphImportService）：
    import_by_config(file_id, config) / import_by_template(file_id, template)
    dedupe_check(...) / conflict_check(...) / get_graph(knowledge_id, entity_id, concept_id)
- EntityService（entity_service.EntityService）：
    align / disambiguate / matching / search_entities / list_entities / get_entity /
    update_entity / delete_entities / graph_of_entity / link_entities
- RetrievalService（retrieval_service.RetrievalService）：
    kg_search / vector_search / rerank / combined_retrieval
- 知识库 CRUD（POST/GET /knowledge）：GraphImportService 无此方法，直接操作 KnowledgeBase model。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy import func, select

from app.core.exceptions import NotFoundError
from app.core.response import ApiResponse, PageData
from app.models.knowledge import KnowledgeBase
from app.schemas.common import PageReq
from app.schemas.graph import (
    EntityMatchingReq,
    EntitySearchReq,
    EntitySearchResp,
    RerankReq,
    RerankResp,
    VectorSearchReq,
    VectorSearchResp,
)
from app.services.entity_service import EntityService
from app.services.retrieval_service import RetrievalService

router = APIRouter(tags=["知识图谱"])


# ===================== 实例关系预览（Neo4j 查询） =====================

@router.get("/knowledge/relations/preview/stats", response_model=ApiResponse[dict])
def relation_preview_stats(
    entity_type: Annotated[str | None, Query(description="实体类型（按源/目标标签过滤）")] = None,
) -> ApiResponse[dict]:
    """按关系类型统计 Neo4j 中实际存在的实例数量。"""
    from app.services.graph_import_service import GraphImportService
    return ApiResponse.ok(GraphImportService().relation_type_stats(entity_type=entity_type))


@router.get("/knowledge/relations/preview", response_model=ApiResponse[dict])
def relation_preview(
    rel_type: Annotated[str | None, Query(description="关系类型（rel_type 精确匹配）")] = None,
    from_type: Annotated[str | None, Query(description="源实体类型（标签）")] = None,
    to_type: Annotated[str | None, Query(description="目标实体类型（标签）")] = None,
    keyword: Annotated[str | None, Query(description="实体名关键字")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApiResponse[dict]:
    """按条件查询实例三元组（Neo4j REL 关系）。"""
    from app.services.graph_import_service import GraphImportService
    return ApiResponse.ok(
        GraphImportService().relation_instances(
            rel_type=rel_type, from_type=from_type, to_type=to_type,
            keyword=keyword, page=page, page_size=page_size,
        )
    )


# ===================== 知识库 CRUD（直接操作 model） =====================

@router.post("/knowledge", response_model=ApiResponse[dict])
def create_knowledge(
    name: Annotated[str, Body(embed=True)],
    description: Annotated[str | None, Body(embed=True)] = None,
) -> ApiResponse[dict]:
    """创建知识库（GraphImportService 未提供，直接操作 KnowledgeBase）。"""
    from app.connectors.mysql import SessionLocal
    with SessionLocal() as db:
        kb = KnowledgeBase(name=name, description=description, status=1)
        db.add(kb)
        db.commit()
        db.refresh(kb)
        return ApiResponse.ok({"id": kb.id, "name": kb.name, "description": kb.description})


@router.get("/knowledge", response_model=ApiResponse[PageData[dict]])
def list_knowledge(
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[dict]]:
    """知识库列表（分页，直接操作 KnowledgeBase）。"""
    from app.connectors.mysql import SessionLocal
    with SessionLocal() as db:
        base_stmt = select(KnowledgeBase).where(KnowledgeBase.is_deleted == 0, KnowledgeBase.status == 1)
        total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
        items = db.scalars(
            base_stmt.order_by(KnowledgeBase.create_at.desc())
            .offset((page_req.page - 1) * page_req.page_size)
            .limit(page_req.page_size)
        ).all()
        data = [
            {"id": kb.id, "name": kb.name, "description": kb.description, "status": kb.status}
            for kb in items
        ]
        return ApiResponse.ok(
            PageData(items=data, total=total, page=page_req.page, page_size=page_req.page_size)
        )


# ===================== 实体 =====================

@router.get("/knowledge/{knowledge_id}/entities", response_model=ApiResponse[PageData[dict]])
def list_entities(
    knowledge_id: str,
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[dict]]:
    """知识库实体列表（分页）。"""
    result = EntityService().list_entities(
        knowledge_id=int(knowledge_id) if knowledge_id.isdigit() else None,
        page=page_req.page, page_size=page_req.page_size,
    )
    return ApiResponse.ok(
        PageData(
            items=result.get("items", []),
            total=result.get("total", 0),
            page=page_req.page, page_size=page_req.page_size,
        )
    )


@router.get("/knowledge/{knowledge_id}/entities/{entity_id}/graph", response_model=ApiResponse[dict])
def entity_graph(
    knowledge_id: str,
    entity_id: str,
    depth: Annotated[int, Query(ge=0, le=10)] = 2,
) -> ApiResponse[dict]:
    """以实体为中心的子图查询。"""
    result = EntityService().graph_of_entity(entity_id, depth=depth)
    return ApiResponse.ok(result)


@router.get("/knowledge/{knowledge_id}/entities/{entity_id}", response_model=ApiResponse[dict])
def get_entity(
    knowledge_id: str,
    entity_id: str,
) -> ApiResponse[dict]:
    """实体详情。"""
    return ApiResponse.ok(EntityService().get_entity(entity_id))


@router.put("/knowledge/{knowledge_id}/entities/{entity_id}", response_model=ApiResponse[dict])
def update_entity(
    knowledge_id: str,
    entity_id: str,
    payload: Annotated[dict, Body()],
) -> ApiResponse[dict]:
    """更新实体。"""
    return ApiResponse.ok(EntityService().update_entity(entity_id, payload))


@router.post("/knowledge/{knowledge_id}/entities", response_model=ApiResponse[dict])
def delete_entities(
    knowledge_id: str,
    entity_ids: Annotated[list[str], Body(embed=True)],
) -> ApiResponse[dict]:
    """批量删除实体。"""
    return ApiResponse.ok(EntityService().delete_entities(entity_ids))


@router.post("/knowledge/{knowledge_id}/entities/search", response_model=ApiResponse[EntitySearchResp])
def search_entities(
    knowledge_id: str,
    req: EntitySearchReq,
) -> ApiResponse[EntitySearchResp]:
    """实体搜索（图谱遍历）。"""
    result = RetrievalService().kg_search(
        entities=req.entities, depth=req.depth, top_k=req.top_k,
    )
    return ApiResponse.ok(
        EntitySearchResp(
            triples=result.get("triples", []),
            total=result.get("total", 0),
            entities=result.get("entities", []),
        )
    )


@router.get("/knowledge/{knowledge_id}/entities/matching", response_model=ApiResponse[dict])
def entity_matching(
    knowledge_id: str,
    req: EntityMatchingReq,
) -> ApiResponse[dict]:
    """实体对齐匹配。"""
    return ApiResponse.ok(EntityService().matching(req.match_fields))


# ===================== 检索 =====================

@router.post("/knowledge/{knowledge_id}/vector/search", response_model=ApiResponse[VectorSearchResp])
def vector_search(
    knowledge_id: str,
    req: VectorSearchReq,
) -> ApiResponse[VectorSearchResp]:
    """向量检索。"""
    result = RetrievalService().vector_search(
        question=req.question, entity_list=req.entity_list, top_k=req.top_k,
    )
    chunks = [
        {
            "chunk_id": c.get("chunk_id", ""),
            "content": c.get("content", ""),
            "score": c.get("score", 0.0),
            "doc_id": c.get("doc_id"),
            "page": c.get("page"),
        }
        for c in result.get("chunks", [])
    ]
    return ApiResponse.ok(VectorSearchResp(chunks=chunks, total=result.get("total", len(chunks))))


@router.post("/knowledge/{knowledge_id}/rerank", response_model=ApiResponse[RerankResp])
def rerank(
    knowledge_id: str,
    req: RerankReq,
) -> ApiResponse[RerankResp]:
    """检索结果重排序。"""
    result = RetrievalService().rerank(query=req.query, documents=req.documents, top_k=req.top_k)
    return ApiResponse.ok(RerankResp(results=result.get("results", []), total=result.get("total", 0)))


# ===================== 文档-实体关联 =====================

@router.post("/documents/{doc_id}/entity-links", response_model=ApiResponse[dict])
def link_entities(
    doc_id: str,
    entity_ids: Annotated[list[str], Body(embed=True, description="待关联实体 ID 列表")],
) -> ApiResponse[dict]:
    """文档与实体建立关联：将 entity_ids 写回 FileInfo.entity_id（EntityService 未提供文档关联，
    直接操作 FileInfo model）。"""
    from app.connectors.mysql import SessionLocal
    from app.core.exceptions import NotFoundError
    from app.models.file_info import FileInfo
    linked: list[str] = []
    with SessionLocal() as db:
        record = db.get(FileInfo, doc_id)
        if record is None or record.is_deleted == 1:
            raise NotFoundError(f"文件不存在: {doc_id}")
        for entity_id in entity_ids:
            record.entity_id = entity_id
            linked.append(entity_id)
        db.commit()
    return ApiResponse.ok({"doc_id": doc_id, "linked": linked, "total": len(linked)})