"""本地文件存储连接层：替代 MinIO，将文件统一保存到项目 upload/ 目录。

- save_bytes(object_name, data): 保存字节到 upload/<object_name>
- save_file(object_name, src_path): 将本地文件复制到 upload/<object_name>
- download_file(object_name, local_path): 将 upload 对象复制到本地路径
- read_bytes(object_name): 读取 upload 对象字节
- delete_file(object_name): 删除 upload 对象
- resolve_url(object_name): 生成可访问 URL（/static/upload/<object_name>）
- ensure_ready(): 确保 upload 目录存在

object_name 统一为相对 upload 目录的路径（如 file_xxx.pdf）。
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from urllib.parse import quote

from app.core.config import settings
from app.core.exceptions import SmartAskError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.local_storage")

LOCAL_STORAGE_UNAVAILABLE_CODE: int = 20005


def _upload_dir() -> Path:
    """返回 upload 目录 Path，不存在则创建。"""
    path = Path(settings.upload_dir).resolve()
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.error("创建 upload 目录失败: %s", exc)
        raise SmartAskError(
            LOCAL_STORAGE_UNAVAILABLE_CODE,
            f"本地存储目录创建失败: {exc}",
        ) from exc
    return path


def _object_path(object_name: str) -> Path:
    """object_name -> upload 目录下的绝对路径（防目录穿越）。"""
    name = str(object_name or "").strip()
    if not name:
        raise SmartAskError(LOCAL_STORAGE_UNAVAILABLE_CODE, "对象名不能为空")
    # 归一化并校验不能逃逸 upload 目录
    path = (_upload_dir() / name).resolve()
    if not str(path).startswith(str(_upload_dir())):
        raise SmartAskError(LOCAL_STORAGE_UNAVAILABLE_CODE, f"非法对象路径: {name}")
    return path


class LocalStorageClient:
    """本地文件存储操作封装（与 MinioClient 接口对齐）。"""

    def ensure_ready(self) -> None:
        """确保 upload 目录存在（幂等）。"""
        _upload_dir()

    def save_bytes(self, object_name: str, data: bytes, content_type: str | None = None) -> None:
        """保存字节到 upload/<object_name>。"""
        path = _object_path(object_name)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
        except OSError as exc:
            logger.error("本地保存文件失败: %s", exc)
            raise SmartAskError(
                LOCAL_STORAGE_UNAVAILABLE_CODE,
                f"本地保存文件失败: {exc}",
            ) from exc

    def save_file(self, object_name: str, src_path: str, content_type: str | None = None) -> None:
        """将本地文件复制到 upload/<object_name>。"""
        path = _object_path(object_name)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src_path, path)
        except OSError as exc:
            logger.error("本地复制文件失败: %s", exc)
            raise SmartAskError(
                LOCAL_STORAGE_UNAVAILABLE_CODE,
                f"本地复制文件失败: {exc}",
            ) from exc

    def download_file(self, object_name: str, local_path: str) -> None:
        """将 upload 对象复制到 local_path。"""
        src = _object_path(object_name)
        try:
            shutil.copyfile(src, local_path)
        except OSError as exc:
            logger.error("本地下载文件失败: %s", exc)
            raise SmartAskError(
                LOCAL_STORAGE_UNAVAILABLE_CODE,
                f"本地下载文件失败: {exc}",
            ) from exc

    def read_bytes(self, object_name: str) -> bytes:
        """读取 upload 对象字节。"""
        path = _object_path(object_name)
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError as exc:
            logger.error("本地读取文件失败: %s", exc)
            raise SmartAskError(
                LOCAL_STORAGE_UNAVAILABLE_CODE,
                f"本地读取文件失败: {exc}",
            ) from exc

    def delete_file(self, object_name: str) -> None:
        """删除 upload 对象；不存在时静默成功。"""
        path = _object_path(object_name)
        try:
            if path.is_file():
                path.unlink()
        except OSError as exc:
            logger.error("本地删除文件失败: %s", exc)
            raise SmartAskError(
                LOCAL_STORAGE_UNAVAILABLE_CODE,
                f"本地删除文件失败: {exc}",
            ) from exc

    def resolve_url(self, object_name: str, expires_seconds: int = 3600) -> str:
        """生成可访问 URL：/static/upload/<object_name>（由 FastAPI 静态挂载提供）。

        参数与 MinIO get_presigned_url 对齐（expires_seconds 仅兼容，本地无过期）。
        """
        name = str(object_name or "").strip()
        return f"/static/upload/{quote(name)}"

    def resolve_local_path(self, object_name: str) -> str:
        """返回 upload 目录下对象的绝对路径（供 MinerU 等按路径解析使用）。"""
        return str(_object_path(object_name))

    def exists(self, object_name: str) -> bool:
        """判断 upload 对象是否存在。"""
        path = _object_path(object_name)
        return path.is_file()


local_storage_client: LocalStorageClient = LocalStorageClient()
