"""CSV/JSON 导出相关请求与响应模型。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CsvExportReq(BaseModel):
    """导出请求。"""

    export_type: Literal["entities", "relations", "slices"] = Field(description="导出类型")
    file_id: str | None = Field(default=None, description="文件 ID（导出切片时使用）")
    knowledge_id: str | None = Field(default=None, description="知识库 ID（导出实体/关系时使用）")
    format: Literal["csv", "json"] = Field(default="csv", description="导出格式")


class CsvExportResp(BaseModel):
    """导出响应。"""

    download_url: str = Field(description="下载 URL")
    file_name: str = Field(description="文件名")
    row_count: int = Field(default=0, description="导出行数")
