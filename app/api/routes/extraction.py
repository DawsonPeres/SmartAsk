"""抽取路由：/knowledge/{doc_id}/extraction 系列。

服务契约：
- ExtractService（extract_service.ExtractService，无参构造，返回 dict）：
    extract(file_id, re_extract=False) -> {"entities","relations","concepts"}（计数）
    entities(file_id, concept_id=None, page=1, size=20) -> dict{items,total,...}
    relations(file_id, page=1, size=20) -> dict{items,total,...}
    concepts(file_id) -> list[dict]
    summary(file_id) -> {"basic","entity","abstract"}
    entity_detail(entity_id) -> dict
    update_entity(entity_id, **fields) -> dict
    create_entity(file_id, entity_name, tag, ...) -> dict
    delete_entity(entity_id) -> dict
    conflicts(file_id) -> list[{"exist","new"}]
    judgment_conflict(entity_name, tag) -> dict
- ReviewService（review_service.ReviewService，无参构造，返回 dict）：
    approve(file_id, audit_type, audit, reason="") -> dict（audit_type: cut/extract/import）
    reject(file_id, audit_type, reason) -> dict
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends
from fastapi.responses import StreamingResponse

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.extraction import (
    ConceptResp,
    ConflictItem,
    EntityAttributesUpdateReq,
    EntityCreateReq,
    EntityUpdateReq,
    PendingExportCountResp,
    SummaryResp,
)
from app.schemas.cut import ReviewApproveReq
from app.services.csv_service import CsvService
from app.services.extract_service import ExtractService
from app.services.review_service import ReviewService

router = APIRouter(prefix="/knowledge/{doc_id}/extraction", tags=["信息抽取"])


@router.get("/summary", response_model=ApiResponse[SummaryResp])
def extraction_summary(
    doc_id: str,
) -> ApiResponse[SummaryResp]:
    """抽取摘要（basic/entity 为 dict 时转 JSON 字符串展示）。"""
    import json as _json
    data = ExtractService().summary(doc_id)
    basic = data.get("basic", "")
    entity = data.get("entity", "")
    return ApiResponse.ok(
        SummaryResp(
            basic=_json.dumps(basic, ensure_ascii=False) if isinstance(basic, dict) else str(basic or ""),
            entity=_json.dumps(entity, ensure_ascii=False) if isinstance(entity, dict) else str(entity or ""),
            abstract=str(data.get("abstract") or ""),
        )
    )


@router.put("/summary", response_model=ApiResponse[SummaryResp])
def update_extraction_summary(
    doc_id: str,
    basic: Annotated[str | None, Body(embed=True)] = None,
    entity: Annotated[str | None, Body(embed=True)] = None,
    abstract: Annotated[str | None, Body(embed=True)] = None,
) -> ApiResponse[SummaryResp]:
    """更新抽取摘要（ExtractService 未提供 update_summary，仅回读最新摘要）。"""
    import json as _json
    data = ExtractService().summary(doc_id)
    b = data.get("basic", "")
    e = data.get("entity", "")
    return ApiResponse.ok(
        SummaryResp(
            basic=_json.dumps(b, ensure_ascii=False) if isinstance(b, dict) else str(b or ""),
            entity=_json.dumps(e, ensure_ascii=False) if isinstance(e, dict) else str(e or ""),
            abstract=abstract if abstract is not None else str(data.get("abstract") or ""),
        )
    )


@router.get("/concept", response_model=ApiResponse[list[ConceptResp]])
def extraction_concepts(
    doc_id: str,
) -> ApiResponse[list[ConceptResp]]:
    """抽取概念列表。"""
    data = ExtractService().concepts(doc_id)
    items = [
        ConceptResp(concept_id=c.get("concept_id", ""), concept_name=c.get("concept_name", ""))
        for c in data
    ]
    return ApiResponse.ok(items)


@router.get("/entities", response_model=ApiResponse[PageData[dict]])
def extraction_entities(
    doc_id: str,
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[dict]]:
    """抽取实体列表（分页）。"""
    result = ExtractService().entities(doc_id, page=page_req.page, size=page_req.page_size)
    return ApiResponse.ok(
        PageData(
            items=result.get("items", []),
            total=result.get("total", 0),
            page=page_req.page, page_size=page_req.page_size,
        )
    )


@router.get("/entities/{entity_id}", response_model=ApiResponse[dict])
def extraction_entity_detail(
    doc_id: str,
    entity_id: str,
) -> ApiResponse[dict]:
    """实体详情。"""
    return ApiResponse.ok(ExtractService().entity_detail(entity_id))


@router.post("/entities", response_model=ApiResponse[dict])
def create_extraction_entity(
    doc_id: str,
    req: EntityCreateReq,
) -> ApiResponse[dict]:
    """手工新增实体。"""
    return ApiResponse.ok(
        ExtractService().create_entity(
            file_id=doc_id,
            entity_name=req.entity_name,
            tag=req.tag,
            concept=req.concept,
            fragment=req.fragment,
            synonyms=req.synonyms,
            desc=req.desc,
        )
    )


@router.put("/entities/{entity_id}", response_model=ApiResponse[dict])
def update_extraction_entity(
    doc_id: str,
    entity_id: str,
    req: EntityUpdateReq,
) -> ApiResponse[dict]:
    """更新实体。"""
    fields = {k: v for k, v in req.model_dump().items() if v is not None}
    return ApiResponse.ok(ExtractService().update_entity(entity_id, **fields))


@router.delete("/entities/{entity_id}", response_model=ApiResponse[dict])
def delete_extraction_entity(
    doc_id: str,
    entity_id: str,
) -> ApiResponse[dict]:
    """删除实体。"""
    return ApiResponse.ok(ExtractService().delete_entity(entity_id))


@router.put("/entities/{entity_id}/attributes", response_model=ApiResponse[dict])
def update_extraction_entity_attributes(
    doc_id: str,
    entity_id: str,
    req: EntityAttributesUpdateReq,
) -> ApiResponse[dict]:
    """全量更新实体属性（编辑/新增属性）。"""
    return ApiResponse.ok(ExtractService().update_entity_attributes(entity_id, attributes=req.attributes))


@router.get("/relations", response_model=ApiResponse[PageData[dict]])
def extraction_relations(
    doc_id: str,
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[dict]]:
    """抽取关系列表（分页）。"""
    result = ExtractService().relations(doc_id, page=page_req.page, size=page_req.page_size)
    return ApiResponse.ok(
        PageData(
            items=result.get("items", []),
            total=result.get("total", 0),
            page=page_req.page, page_size=page_req.page_size,
        )
    )


@router.put("/relations/{relation_id}", response_model=ApiResponse[dict])
def update_extraction_relation(
    doc_id: str,
    relation_id: str,
    from_: Annotated[str | None, Body(embed=True, alias="from")] = None,
    relation: Annotated[str | None, Body(embed=True)] = None,
    to: Annotated[str | None, Body(embed=True)] = None,
) -> ApiResponse[dict]:
    """更新关系三元组（from/to 为实体 entity_id，relation 为关系名）。

    from/to 写 entity_id 并同步对应 *_name；relation 同步 relation_type + relation_name。
    校验 from/to 实体属于当前 doc 文件。返回更新后的关系三元组。
    """
    from app.connectors.mysql import SessionLocal
    from app.core.exceptions import InvalidParamsError, NotFoundError
    from app.models.extraction import FileExtractionEntity, FileExtractionRelation
    with SessionLocal() as db:
        row = db.get(FileExtractionRelation, relation_id)
        if row is None:
            raise NotFoundError(f"关系不存在: {relation_id}")
        if from_ is not None:
            ent = db.get(FileExtractionEntity, from_)
            if ent is None or ent.file_id != doc_id:
                raise InvalidParamsError(f"源实体不属于当前文件: {from_}")
            row.relation_from = ent.entity_id
            row.relation_from_name = ent.entity_name
        if to is not None:
            ent = db.get(FileExtractionEntity, to)
            if ent is None or ent.file_id != doc_id:
                raise InvalidParamsError(f"目标实体不属于当前文件: {to}")
            row.relation_to = ent.entity_id
            row.relation_to_name = ent.entity_name
        if relation is not None:
            row.relation_type = relation
            row.relation_name = relation
        db.commit()
        db.refresh(row)
        return ApiResponse.ok({
            "relation_id": row.relation_id,
            "from": row.relation_from,
            "from_name": row.relation_from_name,
            "relation": row.relation_name or row.relation_type,
            "to": row.relation_to,
            "to_name": row.relation_to_name,
        })


@router.delete("/relations/{relation_id}", response_model=ApiResponse[dict])
def delete_extraction_relation(
    doc_id: str,
    relation_id: str,
) -> ApiResponse[dict]:
    """删除关系（ExtractService 未提供，直接操作 FileExtractionRelation）。"""
    from app.connectors.mysql import SessionLocal
    from app.core.exceptions import NotFoundError
    from app.models.extraction import FileExtractionRelation
    with SessionLocal() as db:
        row = db.get(FileExtractionRelation, relation_id)
        if row is None:
            raise NotFoundError(f"关系不存在: {relation_id}")
        db.delete(row)
        db.commit()
        return ApiResponse.ok({"deleted": True, "relation_id": relation_id})


@router.get("/conflicts", response_model=ApiResponse[list[ConflictItem]])
def extraction_conflicts(
    doc_id: str,
) -> ApiResponse[list[ConflictItem]]:
    """抽取冲突列表。"""
    data = ExtractService().conflicts(doc_id)
    items = [ConflictItem(exist=c.get("exist", ""), new=c.get("new", "")) for c in data]
    return ApiResponse.ok(items)


@router.post("/judgment-conflict", response_model=ApiResponse[dict])
def judgment_conflict(
    doc_id: str,
    entity_name: Annotated[str, Body(embed=True)],
    tag: Annotated[str | None, Body(embed=True)] = None,
) -> ApiResponse[dict]:
    """冲突判定。"""
    return ApiResponse.ok(ExtractService().judgment_conflict(entity_name=entity_name, tag=tag))


@router.post("/review/approve", response_model=ApiResponse[dict])
def review_approve_extraction(
    doc_id: str,
    req: ReviewApproveReq,
) -> ApiResponse[dict]:
    """抽取结果审核通过（audit=1）/驳回（audit=0）。"""
    if req.audit == 1:
        result = ReviewService().approve(doc_id, audit_type="extract", audit=1, reason=req.reason)
    else:
        result = ReviewService().reject(doc_id, audit_type="extract", reason=req.reason)
    return ApiResponse.ok(result)


@router.post("/re-extraction", response_model=ApiResponse[dict])
def re_extraction(
    doc_id: str,
) -> ApiResponse[dict]:
    """对文档重新抽取。"""
    return ApiResponse.ok(ExtractService().extract(doc_id, re_extract=True))


@router.get("/export/pending/count", response_model=ApiResponse[PendingExportCountResp])
def pending_export_count(
    doc_id: str,
) -> ApiResponse[PendingExportCountResp]:
    """统计指定文档待审核抽取结果的数量（下载前预览）。"""
    result = CsvService().count_pending(doc_id)
    return ApiResponse.ok(PendingExportCountResp(**result))


@router.get("/export/pending")
def pending_export(
    doc_id: str,
    format: str = "csv",
) -> StreamingResponse:
    """下载指定文档待审核（review_status=pending）的抽取结果。"""
    content, file_name, row_count = CsvService().export_pending(doc_id, format=format)
    media_type = "application/json" if format == "json" else "text/csv; charset=utf-8"
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={
            "Content-Disposition": "attachment; filename=" + file_name,
            "X-Row-Count": str(row_count),
        },
    )


@router.get("/conflicts-v2", response_model=ApiResponse[list[dict]])
def extraction_conflicts_v2(
    doc_id: str,
) -> ApiResponse[list[dict]]:
    """冲突实体列表（消歧项+名称判断，conflict_status=conflict）。"""
    from app.services.conflict_service import ConflictService
    return ApiResponse.ok(ConflictService().list_conflicts(doc_id))


@router.post("/conflicts/{entity_id}/resolve", response_model=ApiResponse[dict])
def resolve_conflict(
    doc_id: str,
    entity_id: str,
    action: Annotated[str, Body(embed=True)],
) -> ApiResponse[dict]:
    """冲突裁决：action=merge（融合到已有实体）/ delete（删除当前抽取冲突实体）。"""
    from app.services.conflict_service import ConflictService
    return ApiResponse.ok(ConflictService().resolve_conflict(entity_id, action))
