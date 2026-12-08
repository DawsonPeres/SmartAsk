"""Milvus 连接层：向量数据库客户端懒加载单例，操作失败抛 MilvusError。"""
from __future__ import annotations

import logging
from typing import Any

from app.core.config import settings
from app.core.exceptions import MilvusError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.milvus")

_raw_client: Any | None = None  # pymilvus.MilvusClient 实例（延迟导入）


def _get_raw_client() -> Any:
    """懒加载 pymilvus.MilvusClient 单例，失败抛 MilvusError。"""
    global _raw_client
    if _raw_client is None:
        try:
            # 延迟导入：pymilvus 为可选依赖，仅在使用时加载
            from pymilvus import MilvusClient  # type: ignore[import-not-found]

            _raw_client = MilvusClient(uri=settings.milvus_uri)
        except Exception as exc:
            logger.error("Milvus 客户端创建失败: %s", exc)
            raise MilvusError(f"Milvus 客户端创建失败: {exc}") from exc
    return _raw_client


class MilvusClient:
    """Milvus 向量库操作封装（懒加载单例）。"""

    def __init__(self) -> None:
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = _get_raw_client()
        return self._client

    def create_collection_if_missing(self, dim: int = 1024) -> None:
        """若集合不存在则创建（id 主键为 string，向量字段 vector）。"""
        client = self._get_client()
        try:
            if client.has_collection(settings.milvus_collection):
                return
            client.create_collection(
                collection_name=settings.milvus_collection,
                dimension=dim,
                primary_field_name="id",
                id_type="string",
                max_length=64,
                vector_field_name="vector",
                metric_type="COSINE",
                auto_id=False,
                enable_dynamic_field=True,
            )
        except Exception as exc:
            logger.error("Milvus 创建集合失败: %s", exc)
            raise MilvusError(f"Milvus 创建集合失败: {exc}") from exc

    def insert_vectors(
        self,
        ids: list[str] | list[int],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        """批量插入向量与元数据（payload 合并进动态字段）。"""
        client = self._get_client()
        if len(ids) != len(vectors) or len(vectors) != len(payloads):
            raise MilvusError("Milvus 插入参数长度不一致")
        try:
            data: list[dict[str, Any]] = [
                {"id": id_, "vector": vector, **payload}
                for id_, vector, payload in zip(ids, vectors, payloads)
            ]
            client.insert(collection_name=settings.milvus_collection, data=data)
            client.flush(collection_name=settings.milvus_collection)
            logger.info("[Milvus] 写入 %d 条向量到集合 %s", len(data), settings.milvus_collection)
        except Exception as exc:
            logger.error("Milvus 插入向量失败: %s", exc)
            raise MilvusError(f"Milvus 插入向量失败: {exc}") from exc

    def search_vectors(
        self,
        vector: list[float],
        top_k: int,
        filter_expr: str | None = None,
    ) -> list[dict[str, Any]]:
        """向量检索，返回命中记录列表（含 id、distance 与 payload 字段）。"""
        client = self._get_client()
        try:
            result = client.search(
                collection_name=settings.milvus_collection,
                data=[vector],
                limit=top_k,
                filter=filter_expr,
                output_fields=["*"],
            )
            return result[0] if result else []
        except Exception as exc:
            logger.error("Milvus 向量检索失败: %s", exc)
            raise MilvusError(f"Milvus 向量检索失败: {exc}") from exc

    def delete_by_ids(self, ids: list[str] | list[int]) -> None:
        """按主键批量删除向量。"""
        client = self._get_client()
        try:
            client.delete(collection_name=settings.milvus_collection, ids=ids)
        except Exception as exc:
            logger.error("Milvus 删除向量失败: %s", exc)
            raise MilvusError(f"Milvus 删除向量失败: {exc}") from exc


milvus_client: MilvusClient = MilvusClient()
