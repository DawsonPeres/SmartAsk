"""图谱 Schema：实体类型 / 关系类型 / 映射规则 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.models.base import BaseEntity


class GraphEntityType(Base, BaseEntity):
    """图谱实体类型。"""

    __tablename__ = "graph_entity_type"

    type_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="实体类型名称",
    )
    type_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        comment="实体类型编码（唯一）",
    )
    description: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="类型描述",
    )
    attributes: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="属性定义（JSON）",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="状态 1-启用 0-停用",
    )


class GraphRelationType(Base, BaseEntity):
    """图谱关系类型。"""

    __tablename__ = "graph_relation_type"

    relation_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="关系名称",
    )
    relation_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        comment="关系编码（唯一）",
    )
    from_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="源实体类型编码",
    )
    to_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="目标实体类型编码",
    )
    description: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="关系描述",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="状态 1-启用 0-停用",
    )


class GraphSchemaMapping(Base, BaseEntity):
    """图谱 Schema 映射规则。"""

    __tablename__ = "graph_schema_mapping"

    source_table: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="源数据表",
    )
    source_field: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="源字段",
    )
    target_concept: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="目标概念",
    )
    target_property: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="目标属性",
    )
    mapping_rule: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="映射规则（JSON）",
    )