"""操作审计日志 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class AuditLog(Base):
    """操作审计日志。id 为 BigInteger 自增主键。"""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        index=True,
        comment="用户ID",
    )
    conversation_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="会话ID",
    )
    action: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="操作动作",
    )
    detail: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="操作详情",
    )
    ip: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="操作IP",
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )