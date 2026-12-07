"""统一 API 响应包装。所有接口返回 {code, data, message}。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 0
    data: T | None = None
    message: str = "success"

    @classmethod
    def ok(cls, data: T | None = None, message: str = "success") -> "ApiResponse[T]":
        return cls(code=0, data=data, message=message)

    @classmethod
    def error(cls, code: int, message: str, data: T | None = None) -> "ApiResponse[T]":
        return cls(code=code, data=data, message=message)


class PageData(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int