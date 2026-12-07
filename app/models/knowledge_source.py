"""问答消息知识来源 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class QaMessageKnowledgeSource(Base):
    """问答消息引用的知识来源。id 为自增主键。"""

    __tablename__ = "qa_message_knowledge_source"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    message_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属消息ID",
    )
    knowledge_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="知识库ID",
    )
    doc_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="文档ID",
    )
    doc_title: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="文档标题",
    )
    similarity: Mapped[float | None] = mapped_column(
        Numeric(5, 4),
        nullable=True,
        comment="相似度",
    )
    content_snippet: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="内容片段",
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )