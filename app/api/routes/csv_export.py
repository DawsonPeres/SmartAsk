"""CSV/JSON 导出路由：/knowledge/export/csv。

服务契约：CsvService（csv_service.CsvService，无参构造）：
    export(export_type, file_id=None, knowledge_id=None, format="csv") -> (content_bytes, file_name, row_count)
路由层将字节流以附件形式返回下载。
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import Response

from app.core.response import ApiResponse
from app.schemas.csv_export import CsvExportReq, CsvExportResp
from app.services.csv_service import CsvService

router = APIRouter(prefix="/knowledge", tags=["数据导出"])


@router.post("/export/csv", response_model=ApiResponse[CsvExportResp])
def export_csv(
    req: CsvExportReq,
) -> ApiResponse[CsvExportResp]:
    """导出实体/关系/切片为 CSV 或 JSON，返回下载 URL 元信息。"""
    content_bytes, file_name, row_count = CsvService().export(
        export_type=req.export_type,
        file_id=req.file_id,
        knowledge_id=req.knowledge_id,
        format=req.format,
    )
    download_url = f"/knowledge/export/csv/download?name={file_name}"
    return ApiResponse.ok(
        CsvExportResp(download_url=download_url, file_name=file_name, row_count=row_count)
    )


@router.post("/export/csv/download")
def download_csv(
    req: CsvExportReq,
) -> Response:
    """导出并直接返回文件字节流（附件下载）。"""
    content_bytes, file_name, _row_count = CsvService().export(
        export_type=req.export_type,
        file_id=req.file_id,
        knowledge_id=req.knowledge_id,
        format=req.format,
    )
    media_type = "text/csv; charset=utf-8" if req.format == "csv" else "application/json; charset=utf-8"
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{file_name}",
    }
    return Response(content=content_bytes, media_type=media_type, headers=headers)