"""文档路由：/knowledge/documents 系列（文档 = 已上传可处理的文件）。

服务契约：复用 file_service.FileService（无参构造，内部自取会话），文档即文件：
    get(doc_id) -> FileInfo
    list(directory_id=None, keyword=None, file_type=None, page=1, page_size=20) -> dict
    upload(directory_id, file, ...) -> FileInfo
    delete(file_ids: list[str]) -> dict
    update_status(file_id, status, reason) -> FileInfo
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.file import FileDetailResp, FileListResp, FileUploadResp
from app.services.file_service import FileService

router = APIRouter(prefix="/knowledge/documents", tags=["文档管理"])


def _to_detail_resp(info) -> FileDetailResp:
    """FileInfo ORM -> FileDetailResp。"""
    return FileDetailResp(
        file_id=info.file_id,
        file_name=info.original_name,
        file_type=info.file_type,
        file_size=info.file_size,
        file_url=info.file_url or "",
        status=info.status,
        create_at=info.create_at,
        file_path=info.file_path,
        download_url=f"/knowledge/file/download/{info.file_id}",
    )


def _to_list_resp(info) -> FileListResp:
    """FileInfo ORM -> FileListResp。"""
    return FileListResp(
        file_id=info.file_id,
        file_name=info.original_name,
        file_type=info.file_type,
        file_size=info.file_size,
        file_url=info.file_url or "",
        status=info.status,
        create_at=info.create_at,
    )


@router.get("/{doc_id}", response_model=ApiResponse[FileDetailResp])
def get_document(
    doc_id: str,
) -> ApiResponse[FileDetailResp]:
    """文档详情。"""
    info = FileService().get(doc_id)
    return ApiResponse.ok(_to_detail_resp(info))


@router.get("", response_model=ApiResponse[PageData[FileListResp]])
def list_documents(
    page_req: Annotated[PageReq, Depends()],
    keyword: Annotated[str | None, Query(description="文件名关键字")] = None,
    file_type: Annotated[str | None, Query(description="文件类型 docx/pdf/image")] = None,
) -> ApiResponse[PageData[FileListResp]]:
    """文档列表（分页）。"""
    result = FileService().list(
        keyword=keyword, file_type=file_type,
        page=page_req.page, page_size=page_req.page_size,
    )
    items = [_to_list_resp(i) for i in result["items"]]
    return ApiResponse.ok(
        PageData(items=items, total=result["total"], page=result["page"], page_size=result["page_size"])
    )


@router.post("/upload", response_model=ApiResponse[FileUploadResp])
def upload_document(
    file: Annotated[UploadFile, File(description="上传文档")],
    directory_id: Annotated[str | None, Form()] = None,
) -> ApiResponse[FileUploadResp]:
    """上传文档。"""
    info = FileService().upload(directory_id, file)
    return ApiResponse.ok(
        FileUploadResp(
            file_id=info.file_id,
            file_name=info.original_name,
            file_url=info.file_url or "",
            file_size=info.file_size,
        )
    )


@router.put("/{doc_id}", response_model=ApiResponse[FileDetailResp])
def update_document(
    doc_id: str,
    status: Annotated[str | None, Form(description="文件处理状态")] = None,
    reason: Annotated[str | None, Form(description="状态原因/失败原因")] = None,
) -> ApiResponse[FileDetailResp]:
    """更新文档信息（状态流转）。"""
    if status is not None:
        info = FileService().update_status(doc_id, status, reason=reason)
        return ApiResponse.ok(_to_detail_resp(info))
    info = FileService().get(doc_id)
    return ApiResponse.ok(_to_detail_resp(info))


@router.delete("/{doc_id}", response_model=ApiResponse[None])
def delete_document(
    doc_id: str,
) -> ApiResponse[None]:
    """删除文档（逻辑删除）。"""
    FileService().delete([doc_id])
    return ApiResponse.ok()