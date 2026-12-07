"""认证相关请求与响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class LoginReq(BaseModel):
    """登录请求。"""

    username: str = Field(description="用户名")
    password: str = Field(description="密码")


class LoginResp(BaseModel):
    """登录响应。"""

    access_token: str = Field(description="访问令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    user_id: str = Field(description="用户 ID")
    role: str = Field(description="用户角色")
