"""API 依赖注入：数据库会话、当前用户、Redis 客户端。

- get_db: 复用 connectors.mysql.get_db 的 SQLAlchemy 会话生成器
- get_current_user: 从 Authorization Bearer Token 解析并校验用户（调 auth_service.AuthService）
- get_redis: 复用 connectors.redis.get_redis 的 Redis 客户端（连接失败降级返回 None）

注意：SmartAsk 服务层统一无参构造（内部 SessionLocal() 自取会话），
因此 get_current_user 只负责解析 Token 并调 AuthService，不注入 db。
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Header, WebSocket
from sqlalchemy.orm import Session

from app.connectors.mysql import get_db as mysql_get_db
from app.connectors.redis import get_redis as redis_get_redis
from app.core.exceptions import ErrorCode, SmartAskError
from app.services.auth_service import AuthService

# 数据库会话依赖：复用 connectors.mysql 的生成器
DbSession = Annotated[Session, Depends(mysql_get_db)]


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> Any:
    """解析 Authorization: Bearer <token>，调用 AuthService.get_current_user 校验并返回用户。"""
    if not authorization:
        raise SmartAskError(ErrorCode.UNAUTHORIZED, "未提供认证信息")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise SmartAskError(ErrorCode.UNAUTHORIZED, "认证 Token 为空")
    return AuthService().get_current_user(token)


CurrentUser = Annotated[Any, Depends(get_current_user)]


def get_current_user_ws(websocket: WebSocket) -> Any:
    """WebSocket 场景的当前用户解析：优先取 query 参数 user_id，其次取 Authorization 头。"""
    user_id: str | None = websocket.query_params.get("user_id")
    if user_id:
        return {"user_id": int(user_id)} if user_id.isdigit() else {"user_id": user_id}
    token: str | None = websocket.query_params.get("token")
    authorization: str | None = websocket.headers.get("authorization")
    token = (token or authorization or "").removeprefix("Bearer ").strip()
    if not token:
        raise SmartAskError(ErrorCode.UNAUTHORIZED, "未提供认证信息")
    return {"token": token}


# Redis 依赖：复用 connectors.redis 的懒加载单例（连接失败返回 None，调用方自行降级）
RedisClient = Annotated[Any | None, Depends(redis_get_redis)]