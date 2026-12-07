"""文件路由：/knowledge/file 系列。

服务契约：FileService（file_service.FileService，无参构造，内部自取会话）：
    upload(directory_id: str | None, file: UploadFile, action=2, knowledge_id=None, entity_id=None) -> FileInfo
    list(directory_id=None, keyword=None, file_type=None, page=1, page_size=20) -> {"items": list[FileInfo], "total", "page", "page_size"}
    delete(file_ids: list[str]) -> {"deleted": list[str], "total": int}
    get(file_id: str) -> FileInfo
    download(file_id: str) -> bytes
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.file import FileDetailResp, FileListResp, FileUploadResp
from app.services.file_service import FileService

router = APIRouter(prefix="/knowledge/file", tags=["文件管理"])


def _to_upload_resp(info) -> FileUploadResp:
    """FileInfo ORM -> FileUploadResp。"""
    return FileUploadResp(
        file_id=info.file_id,
        file_name=info.original_name,
        file_url=info.file_url or "",
        file_size=info.file_size,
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


@router.post("/upload", response_model=ApiResponse[FileUploadResp])
def upload_file(
    file: Annotated[UploadFile, File(description="上传文件")],
    directory_id: Annotated[str | None, Form()] = None,
) -> ApiResponse[FileUploadResp]:
    """单文件上传。"""
    info = FileService().upload(directory_id, file)
    return ApiResponse.ok(_to_upload_resp(info))


@router.post("/batch-upload", response_model=ApiResponse[list[FileUploadResp]])
def batch_upload(
    files: Annotated[list[UploadFile], File(description="批量文件")],
    directory_id: Annotated[str | None, Form()] = None,
) -> ApiResponse[list[FileUploadResp]]:
    """批量上传文件。"""
    resp: list[FileUploadResp] = []
    for f in files:
        info = FileService().upload(directory_id, f)
        resp.append(_to_upload_resp(info))
    return ApiResponse.ok(resp)


@router.delete("", response_model=ApiResponse[None])
def delete_file(
    file_ids: Annotated[list[str], Query(description="待删除文件 ID 列表")],
) -> ApiResponse[None]:
    """删除文件（逻辑删除，支持批量）。"""
    FileService().delete(file_ids)
    return ApiResponse.ok()


@router.put("/{file_id}", response_model=ApiResponse[FileDetailResp])
def update_file(
    file_id: str,
    status: Annotated[str | None, Form(description="文件处理状态 uploading/slicing/extracting/importing/done/failed")] = None,
    reason: Annotated[str | None, Form(description="状态原因/失败原因")] = None,
) -> ApiResponse[FileDetailResp]:
    """更新文件信息（当前支持状态流转，如重命名/移目录待 FileService 扩展）。"""
    if status is not None:
        info = FileService().update_status(file_id, status, reason=reason)
        return ApiResponse.ok(_to_detail_resp(info))
    info = FileService().get(file_id)
    return ApiResponse.ok(_to_detail_resp(info))


@router.get("/list", response_model=ApiResponse[PageData[FileListResp]])
def list_files(
    page_req: Annotated[PageReq, Depends()],
    directory_id: Annotated[str | None, Query()] = None,
    keyword: Annotated[str | None, Query(description="文件名关键字")] = None,
    file_type: Annotated[str | None, Query(description="文件类型 docx/pdf/image")] = None,
) -> ApiResponse[PageData[FileListResp]]:
    """文件列表（分页）。"""
    result = FileService().list(
        directory_id=directory_id, keyword=keyword, file_type=file_type,
        page=page_req.page, page_size=page_req.page_size,
    )
    items = [_to_list_resp(i) for i in result["items"]]
    return ApiResponse.ok(
        PageData(items=items, total=result["total"], page=result["page"], page_size=result["page_size"])
    )


@router.get("/{file_id}", response_model=ApiResponse[FileDetailResp])
def get_file(
    file_id: str,
) -> ApiResponse[FileDetailResp]:
    """文件详情。"""
    info = FileService().get(file_id)
    return ApiResponse.ok(_to_detail_resp(info))


@router.get("/download/{file_id}")
def download_file(
    file_id: str,
) -> StreamingResponse:
    """文件下载，返回二进制流。"""
    data = FileService().download(file_id)
    info = FileService().get(file_id)
    file_name = info.original_name or info.file_name
    # 中文文件名需 URL 编码后放入 Content-Disposition（HTTP 头仅支持 ASCII）
    from urllib.parse import quote
    encoded_name = quote(file_name)
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
    }
    return StreamingResponse(
        iter([data]),
        media_type="application/octet-stream",
        headers=headers,
    )