"""切分（Cut）相关请求与响应模型。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CutOverviewItem(BaseModel):
    """切分结果概览项。"""

    sort_id: int = Field(description="排序号")
    segments_id: str = Field(description="切分片段 ID")


class CutSegmentResp(BaseModel):
    """切分片段响应。"""

    doc_id: str = Field(description="文档 ID")
    segments_id: str = Field(description="切分片段 ID")
    segments_content: str = Field(description="片段内容")
    page: int | None = Field(default=None, description="所在页码")
    abstract: str | None = Field(default=None, description="片段摘要")
    keyword: list[str] | None = Field(default=None, description="片段关键词列表")


class CutSegmentUpdateReq(BaseModel):
    """更新切分片段请求。"""

    content: str | None = Field(default=None, description="片段内容")
    abstract: str | None = Field(default=None, description="片段摘要")
    keywords: list[str] | None = Field(default=None, description="关键词列表")
    title: str | None = Field(default=None, description="片段标题（新增片段时用）")


class ReviewApproveReq(BaseModel):
    """审核通过/驳回请求。"""

    audit: Literal[0, 1] = Field(description="审核结果：0 驳回，1 通过")
    reason: str = Field(default="", description="审核意见/原因")
