"""通用请求模型：分页、ID 等。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class PageReq(BaseModel):
    """分页请求参数。"""

    page: int = Field(default=1, ge=1, description="页码，从 1 开始")
    page_size: int = Field(default=20, ge=1, le=100, description="每页条数")


class IdReq(BaseModel):
    """按 ID 操作请求。"""

    id: str = Field(description="资源 ID")
