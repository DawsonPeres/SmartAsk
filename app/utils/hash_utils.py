"""文件与数据哈希工具（SHA-256）。"""
from __future__ import annotations

import hashlib

_CHUNK_SIZE: int = 1024 * 1024  # 1MB


def sha256_file(path: str) -> str:
    """计算文件 SHA-256 十六进制摘要（分块读取，支持大文件）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(_CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    """计算字节串 SHA-256 十六进制摘要。"""
    return hashlib.sha256(data).hexdigest()
