"""会话与消息相关请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreateReq(BaseModel):
    """创建会话请求。"""

    knowledge_id: str | None = Field(default=None, description="知识库 ID")
    first_message: str | None = Field(default=None, description="首条消息内容")
    default_kb_code: str | None = Field(default=None, description="默认知识库编码")


class ConversationResp(BaseModel):
    """会话列表项响应。"""

    conversation_id: str = Field(description="会话 ID")
    title: str = Field(description="会话标题")
    summary_status: bool = Field(default=False, description="摘要生成状态")
    last_message_time: datetime | None = Field(default=None, description="最后消息时间")
    message_count: int = Field(default=0, description="消息数量")


class GraphTraceabilityItem(BaseModel):
    """图谱溯源项。"""

    source_entity: str = Field(description="起始实体")
    relation: str = Field(description="关系")
    target_entity: str = Field(description="目标实体")
    evidence: str | None = Field(default=None, description="证据片段")


class FileTraceabilityItem(BaseModel):
    """文件溯源项。"""

    file_id: str = Field(description="文件 ID")
    file_name: str = Field(description="文件名")
    segments: list[str] = Field(default_factory=list, description="引用片段列表")


class MessageResp(BaseModel):
    """消息响应。"""

    message_id: str = Field(description="消息 ID")
    role: str = Field(description="角色：user/assistant/system")
    content: str = Field(description="消息内容")
    status: str = Field(description="消息状态")
    create_time: datetime = Field(description="创建时间")
    knowledge_id: str | None = Field(default=None, description="知识库 ID")
    knowledge_name: str | None = Field(default=None, description="知识库名称")
    graph_traceability: list[GraphTraceabilityItem] = Field(default_factory=list, description="图谱溯源列表")
    files_traceability: list[FileTraceabilityItem] = Field(default_factory=list, description="文件溯源列表")


class IntentResp(BaseModel):
    """意图响应。"""

    intent_code: str = Field(description="意图编码")
    intent_name: str = Field(description="意图名称")


class ConversationListResp(BaseModel):
    """会话列表（按时间分组）响应。"""

    today: list[ConversationResp] = Field(default_factory=list, description="今天的会话")
    last_7_days: list[ConversationResp] = Field(default_factory=list, description="近 7 天会话")
    last_30_days: list[ConversationResp] = Field(default_factory=list, description="近 30 天会话")
    earlier: list[ConversationResp] = Field(default_factory=list, description="更早的会话")
