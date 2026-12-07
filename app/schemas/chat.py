"""WebSocket 聊天协议相关请求与响应模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class WsEnvelope(BaseModel):
    """WebSocket 消息信封。type 取值见 core.constants 的 WS_CLIENT_TYPES / WS_SERVER_TYPES。"""

    type: str = Field(description="消息类型")
    request_id: str | None = Field(default=None, description="请求 ID")
    connection_id: str | None = Field(default=None, description="连接 ID")
    timestamp: int | None = Field(default=None, description="时间戳（毫秒）")
    data: Any = Field(default=None, description="消息数据")


class ChatSendReq(BaseModel):
    """发送聊天消息请求。"""

    content: str = Field(description="消息内容")
    knowledge_id: str | None = Field(default=None, description="知识库 ID，为空使用默认知识库")
    intent_code: str | None = Field(default=None, description="意图编码，为空自动识别")


class IntentConfirmReq(BaseModel):
    """意图确认请求。"""

    intent_code: str = Field(description="确认的意图编码")
    supplement: str | None = Field(default=None, description="补充说明")
    intent_problems: list[str] = Field(default_factory=list, description="意图问题列表")


class EntityConfirmReq(BaseModel):
    """实体确认请求。"""

    entity: str = Field(description="确认的实体")
    supplement: str | None = Field(default=None, description="补充说明")


class AnswerStreamData(BaseModel):
    """答案流式数据。"""

    sequence: int = Field(default=0, description="分片序号")
    content: str = Field(default="", description="分片内容")
    is_last: bool = Field(default=False, description="是否最后一分片")


class StageStatusData(BaseModel):
    """问答阶段状态数据。"""

    status: str = Field(description="阶段状态，取值见 core.constants 的 QaStage")
    detail: str | None = Field(default=None, description="状态详情")
    intent_list: list[str] = Field(default_factory=list, description="候选意图列表")
    entity_list: list[str] = Field(default_factory=list, description="对齐实体列表")
    log: str | None = Field(default=None, description="思考日志")
    message: str | None = Field(default=None, description="提示消息")
    split_problem: str | None = Field(default=None, description="拆分后的问题")
