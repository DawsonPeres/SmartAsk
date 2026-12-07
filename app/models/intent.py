"""问答意图分类 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class QaIntentCategory(Base):
    """意图分类。intent_code 为字符串主键。"""

    __tablename__ = "qa_intent_category"

    intent_code: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="意图编码（字符串主键）",
    )
    intent_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="意图名称",
    )
    sort: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="排序值",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="状态 1-启用 0-停用",
    )
    description: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="意图描述",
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