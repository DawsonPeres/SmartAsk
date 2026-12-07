"""统一异常体系与错误码。"""
from __future__ import annotations

from enum import IntEnum


class ErrorCode(IntEnum):
    """业务错误码枚举。"""
    SUCCESS = 0
    # 通用错误 10001-19999
    INVALID_PARAMS = 10001
    INTERNAL_ERROR = 10003
    UNAUTHORIZED = 10005
    FORBIDDEN = 10007
    NOT_FOUND = 10008
    # 文件错误 20001-29999
    FILE_NOT_FOUND = 20001
    FILE_TOO_LARGE = 20002
    FILE_UPLOAD_FAILED = 20005
    FILE_EXISTS = 20006
    # 切分错误 30001-39999
    SLICE_NOT_FOUND = 30001
    SLICE_PARSE_FAILED = 30002
    # 抽取错误 40001-49999
    EXTRACTION_NOT_FOUND = 40001
    EXTRACTION_FAILED = 40002
    MODEL_UNAVAILABLE = 40004
    MODEL_RATE_LIMITED = 40005
    # 图库错误 80001-89999
    NEO4J_ERROR = 80001
    NEO4J_UNAVAILABLE = 80002
    SCHEMA_ERROR = 80003
    # 向量库错误 90001-99999
    MILVUS_ERROR = 90001

    @property
    def message(self) -> str:
        """错误码默认消息。"""
        messages = {
            0: "success",
            10001: "参数不合法",
            10003: "服务内部错误",
            10005: "未认证，请登录",
            10007: "无权限访问",
            10008: "资源不存在",
            20001: "文件不存在",
            20002: "文件大小超过限制",
            20005: "文件上传失败",
            20006: "文件已存在",
            30001: "切片不存在",
            30002: "切片解析失败",
            40001: "抽取结果不存在",
            40002: "抽取失败",
            40004: "模型服务不可用",
            40005: "模型请求过于频繁",
            80001: "图库操作失败",
            80002: "图库不可用",
            80003: "Schema 错误",
            90001: "向量库操作失败",
        }
        return messages.get(self.value, "未知错误")


class SmartAskError(Exception):
    """业务异常基类。"""

    def __init__(
        self,
        error_code: int | ErrorCode = ErrorCode.INTERNAL_ERROR,
        detail: str | None = None,
    ) -> None:
        self.error_code = int(error_code) if isinstance(error_code, ErrorCode) else error_code
        self.detail = detail or ErrorCode(error_code).message if isinstance(error_code, ErrorCode) else detail or "操作失败"
        super().__init__(self.detail)


class NotFoundError(SmartAskError):
    def __init__(self, detail: str = "资源不存在"):
        super().__init__(ErrorCode.NOT_FOUND, detail)


class InvalidParamsError(SmartAskError):
    def __init__(self, detail: str = "参数不合法"):
        super().__init__(ErrorCode.INVALID_PARAMS, detail)


class FileNotFoundError(SmartAskError):
    def __init__(self, detail: str = "文件不存在"):
        super().__init__(ErrorCode.FILE_NOT_FOUND, detail)


class ModelUnavailableError(SmartAskError):
    def __init__(self, detail: str = "模型服务不可用"):
        super().__init__(ErrorCode.MODEL_UNAVAILABLE, detail)


class Neo4jError(SmartAskError):
    def __init__(self, detail: str = "图库操作失败"):
        super().__init__(ErrorCode.NEO4J_ERROR, detail)


class MilvusError(SmartAskError):
    def __init__(self, detail: str = "向量库操作失败"):
        super().__init__(ErrorCode.MILVUS_ERROR, detail)