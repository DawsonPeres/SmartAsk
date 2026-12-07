"""ID 生成工具。"""
from __future__ import annotations

import uuid


def generate_id(prefix: str) -> str:
    """生成带前缀的唯一 ID：prefix + uuid4 hex 前 16 位。

    例：generate_id("doc") -> "doc3f2a9c1b7d4e8f0a"
    """
    return f"{prefix}{uuid.uuid4().hex[:16]}"
