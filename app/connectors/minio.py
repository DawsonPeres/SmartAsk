"""MinIO 连接层：对象存储客户端懒加载单例，操作失败抛 SmartAskError(20005)。"""
from __future__ import annotations

import io
import logging

from minio import Minio

from app.core.config import settings
from app.core.exceptions import SmartAskError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.minio")

MINIO_UNAVAILABLE_CODE: int = 20005

_raw_client: Minio | None = None


def _build_client() -> Minio:
    """创建 MinIO 原生客户端，失败时抛 SmartAskError(20005)。"""
    global _raw_client
    if _raw_client is None:
        try:
            _raw_client = Minio(
                settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                secure=settings.minio_secure,
            )
        except Exception as exc:
            logger.error("MinIO 客户端创建失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 客户端创建失败: {exc}",
            ) from exc
    return _raw_client


class MinioClient:
    """MinIO 对象存储操作封装（懒加载单例）。"""

    def __init__(self) -> None:
        self._client: Minio | None = None

    def _get_client(self) -> Minio:
        """懒加载并返回底层 MinIO 客户端。"""
        if self._client is None:
            self._client = _build_client()
        return self._client

    def ensure_bucket(self) -> None:
        """确保 settings.minio_bucket 存在，不存在则创建。"""
        client = self._get_client()
        try:
            if not client.bucket_exists(settings.minio_bucket):
                client.make_bucket(settings.minio_bucket)
        except Exception as exc:
            logger.error("MinIO bucket 检查/创建失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO bucket 操作失败: {exc}",
            ) from exc

    def upload_file(self, object_name: str, file_path: str, content_type: str) -> None:
        """上传本地文件到 MinIO 指定对象。"""
        client = self._get_client()
        try:
            client.fput_object(
                settings.minio_bucket,
                object_name,
                file_path,
                content_type=content_type,
            )
        except Exception as exc:
            logger.error("MinIO 上传文件失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 上传文件失败: {exc}",
            ) from exc

    def upload_bytes(self, object_name: str, data: bytes, content_type: str) -> None:
        """上传字节数据到 MinIO 指定对象。"""
        client = self._get_client()
        try:
            client.put_object(
                settings.minio_bucket,
                object_name,
                io.BytesIO(data),
                length=len(data),
                content_type=content_type,
            )
        except Exception as exc:
            logger.error("MinIO 上传字节失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 上传字节失败: {exc}",
            ) from exc

    def save_bytes(self, object_name: str, data: bytes, content_type: str | None = None) -> None:
        """对齐 local_storage 接口：保存字节（内容类型可选）。"""
        self.upload_bytes(object_name, data, content_type or "application/octet-stream")

    def read_bytes(self, object_name: str) -> bytes:
        """对齐 local_storage 接口：读取对象字节（下载到内存）。"""
        client = self._get_client()
        try:
            resp = client.get_object(settings.minio_bucket, object_name)
            try:
                return resp.read()
            finally:
                resp.close()
                resp.release_conn()
        except Exception as exc:
            logger.error("MinIO 读取对象失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 读取对象失败: {exc}",
            ) from exc

    def ensure_ready(self) -> None:
        """对齐 local_storage 接口：确保 bucket 存在。"""
        self.ensure_bucket()

    def delete_file(self, object_name: str) -> None:
        """对齐 local_storage 接口：删除对象。"""
        self.delete_object(object_name)

    def resolve_url(self, object_name: str, expires_seconds: int = 3600) -> str:
        """对齐 local_storage 接口：生成可访问 URL（预签名）。"""
        return self.get_presigned_url(object_name, expires_seconds=expires_seconds)

    def download_file(self, object_name: str, local_path: str) -> None:
        """从 MinIO 下载对象到本地文件。"""
        client = self._get_client()
        try:
            client.fget_object(settings.minio_bucket, object_name, local_path)
        except Exception as exc:
            logger.error("MinIO 下载文件失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 下载文件失败: {exc}",
            ) from exc

    def get_presigned_url(self, object_name: str, expires_seconds: int = 3600) -> str:
        """获取对象临时访问 URL（默认 1 小时有效）。"""
        client = self._get_client()
        try:
            return client.presigned_get_object(
                settings.minio_bucket,
                object_name,
                expires=expires_seconds,
            )
        except Exception as exc:
            logger.error("MinIO 生成预签名 URL 失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 生成预签名 URL 失败: {exc}",
            ) from exc

    def delete_object(self, object_name: str) -> None:
        """删除指定对象。"""
        client = self._get_client()
        try:
            client.remove_object(settings.minio_bucket, object_name)
        except Exception as exc:
            logger.error("MinIO 删除对象失败: %s", exc)
            raise SmartAskError(
                MINIO_UNAVAILABLE_CODE,
                f"MinIO 删除对象失败: {exc}",
            ) from exc


minio_client: MinioClient = MinioClient()
