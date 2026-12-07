"""问答消息 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class QaMessage(Base):
    """问答消息。message_id 为字符串主键。"""

    __tablename__ = "qa_message"

    message_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="消息ID（字符串主键）",
    )
    conversation_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属会话ID",
    )
    role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="角色 user/assistant/system",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="消息内容",
    )
    knowledge_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="所属知识库ID",
    )
    intent_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="意图编码（IntentCode）",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="消息状态 1-正常 0-失败",
    )
    sequence: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="会话内消息序号",
    )
    error_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="错误编码",
    )
    error_msg: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="错误信息",
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )
    update_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),
        comment="更新时间",
    )
    is_deleted: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text('0'),
        comment="逻辑删除标记 0-正常 1-已删除",
    )