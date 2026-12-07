"""认证服务（骨架实现）：HMAC-SHA256 签名 token。

TODO(auth): 接入真实用户中心/用户表后，login 校验改为调用用户中心接口，
token 密钥迁移到 settings 环境变量（当前为开发期默认密钥）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from app.core.config import settings
from app.core.exceptions import ErrorCode, SmartAskError
from app.core.logging import get_logger

logger = get_logger("services.auth")

# TODO(auth): 接入真实用户中心后移除开发用户
_DEV_USERS: dict[str, dict[str, Any]] = {
    "admin": {"user_id": 1, "password": "admin123", "role": "admin"},
    "user": {"user_id": 2, "password": "user123", "role": "user"},
}

_TOKEN_TTL_SECONDS: int = 7 * 24 * 3600


def _secret() -> str:
    # TODO(auth): 迁移到 settings / 环境变量，当前为开发期默认值
    return getattr(settings, "auth_token_secret", None) or "smartask-dev-insecure-secret-change-me"


class AuthService:
    """认证服务（骨架）：login / verify / get_current_user。"""

    def login(self, username: str, password: str) -> dict[str, Any]:
        """登录校验（骨架：开发用户表），返回 {access_token, token_type, user_id, role}。"""
        username = (username or "").strip()
        if not username or not password:
            raise SmartAskError(ErrorCode.INVALID_PARAMS, "用户名和密码不能为空")
        user = _DEV_USERS.get(username)
        if user is None or user["password"] != password:
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "用户名或密码错误")
        payload: dict[str, Any] = {
            "user_id": user["user_id"],
            "username": username,
            "role": user["role"],
            "exp": int(time.time()) + _TOKEN_TTL_SECONDS,
        }
        token = self._sign(payload)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": str(user["user_id"]),
            "role": user["role"],
        }

    def verify(self, token: str) -> dict[str, Any]:
        """校验 token（签名 + 有效期），返回载荷字典；无效抛 SmartAskError(UNAUTHORIZED)。"""
        if not token:
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "未提供 token")
        return self._verify_token(token)

    def get_current_user(self, token: str) -> dict[str, Any]:
        """校验 token 并返回当前用户 {user_id, username, role}。"""
        payload = self.verify(token)
        user = _DEV_USERS.get(str(payload.get("username") or ""))
        if user is None:
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "用户不存在或已注销")
        return {
            "user_id": user["user_id"],
            "username": str(payload.get("username") or ""),
            "role": str(payload.get("role") or user["role"]),
        }

    # ---------- 内部工具 ----------
    def _sign(self, payload: dict[str, Any]) -> str:
        body = base64.urlsafe_b64encode(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
        ).rstrip(b"=").decode("ascii")
        sig = hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{body}.{sig}"

    def _verify_token(self, token: str) -> dict[str, Any]:
        try:
            body, sig = token.rsplit(".", 1)
        except ValueError:
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "token 格式错误") from None
        expected = hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "token 签名无效")
        try:
            payload = json.loads(
                base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")
            )
        except Exception:  # noqa: BLE001
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "token 载荷无效") from None
        if not isinstance(payload, dict):
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "token 载荷无效")
        if int(payload.get("exp") or 0) < int(time.time()):
            raise SmartAskError(ErrorCode.UNAUTHORIZED, "token 已过期")
        return payload