"""切分路由：/knowledge/{doc_id}/cut 系列。

服务契约：CutService（cut_service.CutService，无参构造，内部自取会话，返回 dict/ORM）：
    overview(file_id) -> list[dict]（含 sort_id/segments_id/title）
    segments(file_id, segments_id) -> dict（片段详情）
    update_segment(segments_id, content=None, abstract=None, keywords=None) -> dict
    delete_segment(segment_id) -> dict
    re_split(file_id) -> list[FileSlice]
    approve(file_id, audit: int, reason="") -> dict（切分审核入库）
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form

from app.core.response import ApiResponse
from app.schemas.cut import (
    CutOverviewItem,
    CutSegmentResp,
    CutSegmentUpdateReq,
    ReviewApproveReq,
)
from app.services.cut_service import CutService

router = APIRouter(prefix="/knowledge/{doc_id}/cut", tags=["文档切分"])


@router.get("/overview", response_model=ApiResponse[list[CutOverviewItem]])
def cut_overview(
    doc_id: str,
) -> ApiResponse[list[CutOverviewItem]]:
    """切分结果概览。"""
    data = CutService().overview(doc_id)
    items = [
        CutOverviewItem(sort_id=item.get("sort_id", 0), segments_id=item.get("segments_id", ""))
        for item in data
    ]
    return ApiResponse.ok(items)


@router.get("/segments/{segments_id}", response_model=ApiResponse[CutSegmentResp])
def get_cut_segment(
    doc_id: str,
    segments_id: str,
) -> ApiResponse[CutSegmentResp]:
    """切分片段详情。"""
    data = CutService().segments(doc_id, segments_id)
    return ApiResponse.ok(
        CutSegmentResp(
            doc_id=data.get("doc_id", doc_id),
            segments_id=data.get("segments_id", segments_id),
            segments_content=data.get("segments_content", ""),
            page=data.get("page"),
            abstract=data.get("abstract"),
            keyword=data.get("keyword"),
        )
    )


@router.put("/segments/{segments_id}", response_model=ApiResponse[CutSegmentResp])
def update_cut_segment(
    doc_id: str,
    segments_id: str,
    req: CutSegmentUpdateReq,
) -> ApiResponse[CutSegmentResp]:
    """更新切分片段（内容/摘要/关键词）。"""
    data = CutService().update_segment(
        segments_id,
        content=req.content,
        abstract=req.abstract,
        keywords=req.keywords,
    )
    return ApiResponse.ok(
        CutSegmentResp(
            doc_id=data.get("doc_id", doc_id),
            segments_id=data.get("segments_id", segments_id),
            segments_content=data.get("segments_content", ""),
            page=data.get("page"),
            abstract=data.get("abstract"),
            keyword=data.get("keyword"),
        )
    )


@router.delete("/segments/{segment_id}", response_model=ApiResponse[dict])
def delete_cut_segment(
    doc_id: str,
    segment_id: str,
) -> ApiResponse[dict]:
    """删除切分片段。"""
    return ApiResponse.ok(CutService().delete_segment(segment_id))


@router.post("/segments/re-split", response_model=ApiResponse[list[CutSegmentResp]])
def re_split_segments(
    doc_id: str,
) -> ApiResponse[list[CutSegmentResp]]:
    """对文档重新切分。"""
    slices = CutService().re_split(doc_id)
    items = [
        CutSegmentResp(
            doc_id=s.file_id,
            segments_id=s.slice_id,
            segments_content=s.chunk_content,
            page=s.page_number,
            abstract=s.summary,
            keyword=s.keywords,
        )
        for s in slices
    ]
    return ApiResponse.ok(items)


@router.post("/segments", response_model=ApiResponse[CutSegmentResp])
def add_cut_segment(
    doc_id: str,
    req: CutSegmentUpdateReq,
) -> ApiResponse[CutSegmentResp]:
    """手动新增切分片段（写入暂存区，审核通过后随批量入库）。"""
    data = CutService().add_segment(doc_id, content=req.content or "", title=req.title)
    return ApiResponse.ok(
        CutSegmentResp(
            doc_id=data.get("doc_id", doc_id),
            segments_id=data.get("segments_id", ""),
            segments_content=data.get("segments_content", ""),
            page=data.get("page"),
            abstract=data.get("abstract"),
            keyword=data.get("keyword"),
        )
    )


@router.post("/segments/{segments_id}/embed", response_model=ApiResponse[dict])
def embed_cut_segment(
    doc_id: str,
    segments_id: str,
) -> ApiResponse[dict]:
    """单条片段向量化并写入 Milvus（片段级入库操作）。"""
    return ApiResponse.ok(CutService().embed_segment(doc_id, segments_id))


@router.post("/segments/review/approve", response_model=ApiResponse[dict])
def review_approve_cut(
    doc_id: str,
    req: ReviewApproveReq,
) -> ApiResponse[dict]:
    """切分片段审核通过（1）/驳回（0）。"""
    return ApiResponse.ok(CutService().approve(doc_id, audit=req.audit, reason=req.reason))