"""问答会话 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class QaConversation(Base):
    """问答会话。conversation_id 为字符串主键。"""

    __tablename__ = "qa_conversation"

    conversation_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="会话ID（字符串主键）",
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        index=True,
        comment="用户ID",
    )
    title: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="会话标题",
    )
    knowledge_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="所属知识库ID",
    )
    conversation_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="会话摘要",
    )
    summary_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=text('3'),
        comment="摘要状态 1-生成中 2-生成成功 3-未生成",
    )
    summary_generate_time: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="摘要生成时间",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="会话状态 1-正常 0-关闭",
    )
    last_message_time: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="最后消息时间",
    )
    message_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text('0'),
        comment="消息数量",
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