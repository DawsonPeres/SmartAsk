"""Redis 连接层：懒加载单例客户端，连接失败时降级返回 None 不抛异常。"""
from __future__ import annotations

import logging

import redis
from redis import Redis

from app.core.config import settings
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.redis")

_client: Redis | None = None
_failed: bool = False


def get_redis() -> Redis | None:
    """获取 Redis 客户端（懒加载单例）。

    首次调用时创建并 ping 验证连接；连接失败记录日志并返回
    None（降级模式），后续调用不再重试，避免每次请求都阻塞。
    """
    global _client, _failed
    if _client is not None:
        return _client
    if _failed:
        return None
    try:
        _client = redis.from_url(settings.redis_url, decode_responses=True)
        _client.ping()
        return _client
    except Exception as exc:  # noqa: BLE001 - 降级策略：任何连接错误都不抛出
        logger.warning("Redis 连接失败，降级返回 None: %s", exc)
        _client = None
        _failed = True
        return None
