"""文件处理任务路由：/knowledge/process 系列（切分/抽取双线中间模块）。

服务契约：ProcessService（process_service.ProcessService，无参构造，返回 dict）：
    start_cut(file_id, split_rule="auto", link_code=None) -> 任务 dict
    start_extract(file_id, link_code, extract_template) -> 任务 dict
    stop(task_id) -> 任务 dict
    list(task_type=None, status=None, page=1, page_size=20) -> {items,total,page,page_size}
    get(task_id) -> 任务 dict
    progress(task_id) -> {task_id, task_type, file_id, status, stage, progress}
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.process import (
    ProcessPlanCreateReq,
    ProcessTaskProgressResp,
    ProcessTaskResp,
    ProcessTaskStartCutReq,
    ProcessTaskStartExtractReq,
)
from app.services.process_service import ProcessService

router = APIRouter(prefix="/knowledge/process", tags=["文件处理任务"])


def _service() -> ProcessService:
    """处理任务服务实例（无参构造）。"""
    return ProcessService()


@router.post("/tasks/cut", response_model=ApiResponse[ProcessTaskResp])
def start_cut_task(
    req: ProcessTaskStartCutReq,
) -> ApiResponse[ProcessTaskResp]:
    """发起切分任务（选切分规则 h1/h2/auto 或切分规则模板）。"""
    return ApiResponse.ok(
        _service().start_cut(
            file_id=req.file_id,
            task_name=req.task_name,
            split_rule=req.split_rule,
            split_template=req.split_template,
        )
    )


@router.post("/tasks/extract", response_model=ApiResponse[ProcessTaskResp])
def start_extract_task(
    req: ProcessTaskStartExtractReq,
) -> ApiResponse[ProcessTaskResp]:
    """发起抽取任务（选抽取模板 + 消歧项，与切分任务规则一致）。"""
    return ApiResponse.ok(
        _service().start_extract(
            file_id=req.file_id,
            task_name=req.task_name,
            disambiguation=req.disambiguation,
            extract_template=req.extract_template,
        )
    )


@router.post("/plans", response_model=ApiResponse[dict])
def create_plan(
    req: ProcessPlanCreateReq,
) -> ApiResponse[dict]:
    """创建文件级流水线计划（如 切分→抽取），当前任务完成自动执行下一任务。"""
    return ApiResponse.ok(
        _service().start_plan(
            file_id=req.file_id,
            task_name=req.task_name,
            disambiguation=req.disambiguation,
            steps=req.steps,
            split_rule=req.split_rule,
            split_template=req.split_template,
            link_code=req.link_code,
            link_codes=req.link_codes,
            extract_template=req.extract_template,
        )
    )


@router.post("/tasks/{task_id}/stop", response_model=ApiResponse[ProcessTaskResp])
def stop_task(
    task_id: str,
) -> ApiResponse[ProcessTaskResp]:
    """停止任务（中止后续阶段流转）。"""
    return ApiResponse.ok(_service().stop(task_id))


@router.delete("/tasks/{task_id}", response_model=ApiResponse[dict])
def delete_task(
    task_id: str,
) -> ApiResponse[dict]:
    """删除任务（逻辑删除，级联删除日志）。"""
    return ApiResponse.ok(_service().delete_task(task_id))


@router.post("/tasks/{task_id}/retry", response_model=ApiResponse[ProcessTaskResp])
def retry_task(
    task_id: str,
) -> ApiResponse[ProcessTaskResp]:
    """重新执行失败/停止的任务（复用原配置，异步执行）。"""
    return ApiResponse.ok(_service().retry_task(task_id))


@router.get("/tasks", response_model=ApiResponse[PageData[ProcessTaskResp]])
def list_tasks(
    page_req: Annotated[PageReq, Depends()],
    task_type: str | None = None,
    status: str | None = None,
) -> ApiResponse[PageData[ProcessTaskResp]]:
    """任务列表（分页，可按线类型/状态过滤）。"""
    result = _service().list(
        task_type=task_type,
        status=status,
        page=page_req.page,
        page_size=page_req.page_size,
    )
    return ApiResponse.ok(
        PageData(
            items=result.get("items", []),
            total=result.get("total", 0),
            page=page_req.page,
            page_size=page_req.page_size,
        )
    )


@router.get("/tasks/running", response_model=ApiResponse[dict])
def list_running_tasks() -> ApiResponse[dict]:
    """后台运行进程 + 正在执行的切分/抽取任务（线程级）。"""
    return ApiResponse.ok(_service().list_running())


@router.get("/tasks/{task_id}", response_model=ApiResponse[ProcessTaskResp])
def get_task(
    task_id: str,
) -> ApiResponse[ProcessTaskResp]:
    """任务详情（含文件信息、链路概念）。"""
    return ApiResponse.ok(_service().get(task_id))


@router.get("/tasks/{task_id}/progress", response_model=ApiResponse[ProcessTaskProgressResp])
def get_task_progress(
    task_id: str,
) -> ApiResponse[ProcessTaskProgressResp]:
    """任务实时进度。"""
    return ApiResponse.ok(_service().progress(task_id))


@router.get("/tasks/{task_id}/logs", response_model=ApiResponse[dict])
def get_task_logs(
    task_id: str,
) -> ApiResponse[dict]:
    """任务日志列表。"""
    return ApiResponse.ok(_service().list_logs(task_id))


@router.get("/tasks/{task_id}/files/{filename}")
def get_task_file(
    task_id: str,
    filename: str,
) -> StreamingResponse:
    """下载任务导出 CSV 文件（entities.csv / relations.csv）。"""
    from urllib.parse import quote

    data = _service().get_export_file(task_id, filename)
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
    }
    media = "text/csv; charset=utf-8" if filename.endswith(".csv") else "application/octet-stream"
    return StreamingResponse(iter([data]), media_type=media, headers=headers)
