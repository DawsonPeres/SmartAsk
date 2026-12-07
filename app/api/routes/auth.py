"""认证路由：/api/v1/auth 系列。

服务契约：AuthService（auth_service.AuthService，无参构造，返回 dict）：
    login(username: str, password: str) -> {"access_token", "token_type", "user_id", "role"}
    verify(token: str) -> 载荷 dict（无效抛 SmartAskError(UNAUTHORIZED)）
    get_current_user(token: str) -> {"user_id": int, "username": str, "role": str}
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header

from app.core.exceptions import ErrorCode, SmartAskError
from app.core.response import ApiResponse
from app.schemas.auth import LoginReq, LoginResp
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


@router.post("/login", response_model=ApiResponse[LoginResp])
def login(
    req: LoginReq,
) -> ApiResponse[LoginResp]:
    """用户登录。"""
    data = AuthService().login(req.username, req.password)
    return ApiResponse.ok(
        LoginResp(
            access_token=data.get("access_token", ""),
            token_type=data.get("token_type", "bearer"),
            user_id=str(data.get("user_id", "")),
            role=data.get("role", ""),
        )
    )


@router.get("/me", response_model=ApiResponse[dict])
def me(
    authorization: Annotated[str | None, Header()] = None,
) -> ApiResponse[dict]:
    """当前用户信息。"""
    if not authorization:
        raise SmartAskError(ErrorCode.UNAUTHORIZED, "未提供认证信息")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise SmartAskError(ErrorCode.UNAUTHORIZED, "认证 Token 为空")
    return ApiResponse.ok(AuthService().get_current_user(token))
