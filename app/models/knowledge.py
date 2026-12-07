"""知识库 / 知识标签 / 标签-文件关联 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.models.base import BaseEntity


class KnowledgeBase(Base, BaseEntity):
    """知识库。"""

    __tablename__ = "knowledge_base"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="知识库名称",
    )
    description: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="知识库描述",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="状态 1-启用 0-停用",
    )


class KnowledgeTag(Base, BaseEntity):
    """知识标签。"""

    __tablename__ = "knowledge_tag"

    knowledge_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="所属知识库ID",
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="标签名称",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="状态 1-启用 0-停用",
    )

    __table_args__ = (
        UniqueConstraint(
            'knowledge_id',
            'name',
            name="uk_knowledge_tag",
        ),
    )


class KnowledgeTagFile(Base, BaseEntity):
    """知识标签-文件 关联表。"""

    __tablename__ = "knowledge_tag_file"

    tag_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        comment="标签ID",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="文件ID",
    )

    __table_args__ = (
        UniqueConstraint(
            'tag_id',
            'file_id',
            name="uk_knowledge_tag_file",
        ),
    )