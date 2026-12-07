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


class GraphSchemaLink(Base, BaseEntity):
    """图谱 Schema 链路：一组有序概念的抽取链路。

    链路编码唯一（link_code），link_order 为有序概念编码列表（JSON 数组），
    用于抽取规则配置时先选链路、再为链路上各概念/属性维护规则。
    """

    __tablename__ = "graph_schema_link"

    link_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        comment="链路编码（唯一）",
    )
    link_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="链路名称",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="链路说明",
    )
    link_order: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        comment="链路有序概念编码列表（JSON 数组）",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text('1'),
        comment="状态 1-启用 0-停用",
    )