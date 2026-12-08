"""嵌入工具：文本向量化（OpenAI 兼容接口），失败时返回零向量。"""
from __future__ import annotations

import logging
import math
from typing import Any

from app.core.config import settings
from app.core.exceptions import ModelUnavailableError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("utils.embedding")

DEFAULT_DIM: int = 1024  # 与 Milvus 集合默认维度一致


def _embed_query_sync(text: str) -> list[float]:
    """同步调用 OpenAI 兼容 embedding 接口，返回向量列表。"""
    try:
        from openai import OpenAI  # 延迟导入：openai 为可选依赖

        client: OpenAI = OpenAI(api_key=settings.embedding_api_key, base_url=settings.embedding_base_url)
        resp = client.embeddings.create(model=settings.embedding_model, input=[text])
        data: Any = resp.data[0]
        return list(data.embedding)
    except Exception as exc:  # noqa: BLE001 - 任何失败都走零向量降级
        logger.warning("Embedding 调用失败: %s", exc)
        raise ModelUnavailableError(f"Embedding 服务不可用: {exc}") from exc


def embed_texts(texts: list[str], dim: int = DEFAULT_DIM) -> list[list[float]]:
    """批量文本向量化。

    任一文本失败时逐条重试，单条失败返回零向量（保证调用方拿到固定维度向量）。
    """
    vectors: list[list[float]] = []
    for text in texts:
        try:
            vector = _embed_query_sync(text)
            if len(vector) != dim:
                logger.warning("Embedding 维度 %d 与期望 %d 不一致，按截断/补零处理", len(vector), dim)
                vector = _pad_or_truncate(vector, dim)
        except Exception as exc:  # noqa: BLE001
            logger.warning("文本向量化失败，返回零向量: %s", exc)
            vector = [0.0] * dim
        vectors.append(vector)
    logger.info("[Embedding] 向量化完成 %d 条文本，维度 %d，模型 %s", len(vectors), dim, settings.embedding_model)
    return vectors


def _pad_or_truncate(vector: list[float], dim: int) -> list[float]:
    """向量长度对齐到目标维度：过长截断，过短补零。"""
    if len(vector) >= dim:
        return vector[:dim]
    return vector + [0.0] * (dim - len(vector))


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """余弦相似度，维度不一致时按公共前缀计算。"""
    common = min(len(a), len(b))
    if common == 0:
        return 0.0
    dot = sum(x * y for x, y in zip(a[:common], b[:common]))
    norm_a = math.sqrt(sum(x * x for x in a[:common]))
    norm_b = math.sqrt(sum(x * x for x in b[:common]))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)
