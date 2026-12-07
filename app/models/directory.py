"""目录 ORM 模型。"""
from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.models.base import AuditEntity


class Directory(Base, AuditEntity):
    """文件目录。directory_id 为字符串主键（无 id 自增列，数据库表定义如此）。"""

    __tablename__ = "directory"

    directory_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="目录ID（字符串主键）",
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="目录名称",
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="父目录ID",
    )