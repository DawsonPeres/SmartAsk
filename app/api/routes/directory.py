"""目录路由：/knowledge/directory 系列。

服务契约：FileService 未提供目录方法（目录 CRUD 不在其职责），
本路由直接操作 Directory model（任务明确允许）。使用 SessionLocal 自取会话。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.connectors.mysql import SessionLocal
from app.core.exceptions import NotFoundError
from app.core.response import ApiResponse, PageData
from app.models.directory import Directory
from app.schemas.common import PageReq
from app.schemas.file import DirectoryCreateReq, DirectoryResp, DirectoryUpdateReq
from app.utils.ids import generate_id

router = APIRouter(prefix="/knowledge", tags=["目录管理"])


def _to_resp(d: Directory) -> DirectoryResp:
    """Directory ORM -> DirectoryResp。"""
    return DirectoryResp(
        directory_id=d.directory_id,
        name=d.name,
        parent_id=d.parent_id,
        create_at=d.create_at,
    )


@router.post("/directory", response_model=ApiResponse[DirectoryResp])
def create_directory(
    req: DirectoryCreateReq,
) -> ApiResponse[DirectoryResp]:
    """创建目录。"""
    with SessionLocal() as db:
        directory = Directory(
            directory_id=generate_id("dir"),
            name=req.name,
            parent_id=req.parent_id,
        )
        db.add(directory)
        db.commit()
        db.refresh(directory)
        return ApiResponse.ok(_to_resp(directory))


@router.delete("/directory", response_model=ApiResponse[None])
def delete_directory(
    directory_id: str,
) -> ApiResponse[None]:
    """删除目录（逻辑删除）。"""
    with SessionLocal() as db:
        directory = db.get(Directory, directory_id)
        if directory is None or directory.is_deleted:
            raise NotFoundError(f"目录不存在: {directory_id}")
        directory.is_deleted = 1
        db.commit()
        return ApiResponse.ok()


@router.put("/directory/{directory_id}", response_model=ApiResponse[DirectoryResp])
def update_directory(
    directory_id: str,
    req: DirectoryUpdateReq,
) -> ApiResponse[DirectoryResp]:
    """更新目录名称/父目录。"""
    with SessionLocal() as db:
        directory = db.get(Directory, directory_id)
        if directory is None or directory.is_deleted:
            raise NotFoundError(f"目录不存在: {directory_id}")
        if req.name is not None:
            directory.name = req.name
        if req.parent_id is not None:
            directory.parent_id = req.parent_id
        db.commit()
        db.refresh(directory)
        return ApiResponse.ok(_to_resp(directory))


@router.get("/directory/list", response_model=ApiResponse[PageData[DirectoryResp]])
def list_directories(
    page_req: Annotated[PageReq, Depends()],
) -> ApiResponse[PageData[DirectoryResp]]:
    """目录列表（分页）。"""
    with SessionLocal() as db:
        base_stmt = select(Directory).where(Directory.is_deleted == 0)
        total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
        items = db.scalars(
            base_stmt.order_by(Directory.create_at.desc())
            .offset((page_req.page - 1) * page_req.page_size)
            .limit(page_req.page_size)
        ).all()
        resp_items = [_to_resp(d) for d in items]
        return ApiResponse.ok(
            PageData(items=resp_items, total=total, page=page_req.page, page_size=page_req.page_size)
        )


@router.get("/directory/{directory_id}", response_model=ApiResponse[DirectoryResp])
def get_directory(
    directory_id: str,
) -> ApiResponse[DirectoryResp]:
    """目录详情。"""
    with SessionLocal() as db:
        directory = db.get(Directory, directory_id)
        if directory is None or directory.is_deleted:
            raise NotFoundError(f"目录不存在: {directory_id}")
        return ApiResponse.ok(_to_resp(directory))
