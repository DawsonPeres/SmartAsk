"""统一存储连接层：按 STORAGE_BACKEND 环境变量分发到 local 或 minio。

- storage_backend="local"（默认）：本地 upload/ 目录（local_storage_client）
- storage_backend="minio"：MinIO 对象存储（minio_client）

业务代码统一使用 storage_client（save_bytes/read_bytes/delete_file/resolve_url/
resolve_local_path），切换后端只需改环境变量，无需改代码。
"""
from __future__ import annotations

from app.core.config import settings
from app.core.exceptions import InvalidParamsError
from app.core.logging import get_logger

logger = get_logger("connectors.storage")


class StorageClient:
    """统一存储客户端（按配置分发）。"""

    def __init__(self) -> None:
        self._backend: str | None = None
        self._impl: object | None = None

    def _get_impl(self) -> object:
        """按 settings.storage_backend 懒加载底层存储客户端。"""
        backend = str(settings.storage_backend or "local").strip().lower()
        if self._backend != backend or self._impl is None:
            if backend == "minio":
                from app.connectors.minio import minio_client
                self._impl = minio_client
            elif backend == "local":
                from app.connectors.local_storage import local_storage_client
                self._impl = local_storage_client
            else:
                raise InvalidParamsError(f"storage_backend 只能为 local/minio，当前: {backend}")
            self._backend = backend
            logger.info("[存储] 后端切换为 %s", backend)
        return self._impl

    def backend(self) -> str:
        """返回当前存储后端名。"""
        return str(settings.storage_backend or "local").strip().lower()

    def save_bytes(self, object_name: str, data: bytes, content_type: str | None = None) -> None:
        self._get_impl().save_bytes(object_name, data, content_type)

    def read_bytes(self, object_name: str) -> bytes:
        return self._get_impl().read_bytes(object_name)

    def delete_file(self, object_name: str) -> None:
        self._get_impl().delete_file(object_name)

    def resolve_url(self, object_name: str, expires_seconds: int = 3600) -> str:
        return self._get_impl().resolve_url(object_name, expires_seconds)

    def resolve_local_path(self, object_name: str) -> str:
        """返回本地文件路径（仅 local 后端支持；minio 后端抛错提示）。"""
        impl = self._get_impl()
        if hasattr(impl, "resolve_local_path"):
            return impl.resolve_local_path(object_name)
        raise InvalidParamsError("当前存储后端为 minio，不支持本地路径解析")

    def ensure_ready(self) -> None:
        impl = self._get_impl()
        if hasattr(impl, "ensure_ready"):
            impl.ensure_ready()


storage_client: StorageClient = StorageClient()
