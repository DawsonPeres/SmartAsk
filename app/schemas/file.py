"""文件/目录相关请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.core.constants import FileStatus, FileType


class DirectoryCreateReq(BaseModel):
    """创建目录请求。"""

    name: str = Field(description="目录名称")
    parent_id: str | None = Field(default=None, description="父目录 ID，为空表示根目录")


class DirectoryUpdateReq(BaseModel):
    """更新目录请求。"""

    name: str | None = Field(default=None, description="目录名称")
    parent_id: str | None = Field(default=None, description="父目录 ID")


class DirectoryResp(BaseModel):
    """目录响应。"""

    directory_id: str = Field(description="目录 ID")
    name: str = Field(description="目录名称")
    parent_id: str | None = Field(default=None, description="父目录 ID")
    create_at: datetime | None = Field(default=None, description="创建时间")


class FileUploadResp(BaseModel):
    """文件上传响应。"""

    file_id: str = Field(description="文件 ID")
    file_name: str = Field(description="文件名")
    file_url: str = Field(description="文件访问 URL")
    file_size: int = Field(default=0, description="文件大小（字节）")


class FileListResp(BaseModel):
    """文件列表项响应。"""

    file_id: str = Field(description="文件 ID")
    file_name: str = Field(description="文件名")
    file_type: FileType = Field(description="文件类型")
    file_size: int = Field(description="文件大小（字节）")
    file_url: str = Field(description="文件访问 URL")
    status: FileStatus = Field(description="文件处理状态")
    create_at: datetime | None = Field(default=None, description="创建时间")


class FileDetailResp(BaseModel):
    """文件详情响应。"""

    file_id: str = Field(description="文件 ID")
    file_name: str = Field(description="文件名")
    file_type: FileType = Field(description="文件类型")
    file_size: int = Field(description="文件大小（字节）")
    file_url: str = Field(description="文件访问 URL")
    status: FileStatus = Field(description="文件处理状态")
    create_at: datetime | None = Field(default=None, description="创建时间")
    file_path: str | None = Field(default=None, description="文件存储路径")
    download_url: str | None = Field(default=None, description="文件下载 URL")
