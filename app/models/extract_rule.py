"抽取规则配置化：规则模板（extract_rule_template）与规则项（extract_rule_item）ORM 模型。"
from __future__ import annotations

from sqlalchemy import BigInteger, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.models.base import BaseEntity


class ExtractRuleTemplate(Base, BaseEntity):
    """抽取规则模板。

    主键为 template_code（模板编码）；继承 BaseEntity 获得审计字段与逻辑删除标记，
    其中 BaseEntity.id 在本表降级为非主键普通列（主键为 template_code）。
    """

    __tablename__ = "extract_rule_template"

    template_code: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="模板编码（主键）",
    )
    template_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="模板名称",
    )
    rule_category: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="extract",
        server_default=text("'extract'"),
        comment="规则类别 extract-抽取规则 cut-切分规则",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="模板说明",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="状态 1-启用 0-停用",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="版本号",
    )
    # BaseEntity.id 在本表为非主键冗余列（主键为 template_code）
    id: Mapped[int | None] = mapped_column(
        BigInteger,
        primary_key=False,
        autoincrement=False,
        nullable=True,
        comment="冗余自增ID（非主键）",
    )


class ExtractRuleItem(Base, BaseEntity):
    """抽取规则项。id 为 BigInteger 自增主键（继承 BaseEntity）。"""

    __tablename__ = "extract_rule_item"

    template_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属模板编码",
    )
    link_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="所属 schema 链路编码（如 FAILURE_CHAIN）",
    )
    link_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="schema 链路名称（如 故障链路）",
    )
    entity_type: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="抽取要素（实体类型名称，与 schema 实体 type_name 一致）",
    )
    entity_type_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="关联 schema 实体类型编码（type_code）",
    )
    attr_name: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="属性名（为空表示实体本身级规则）",
    )
    rule_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="抽取规则（regex-正则表达式 / prompt-提示词文本 / image-图片说明）",
    )
    new_rule_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="新的抽取规则",
    )
    supplement_rule: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="补充抽取规则",
    )
    process_mode: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="处理方式（兼容旧字段）",
    )
    rule_type: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        default="prompt",
        server_default=text("'prompt'"),
        comment="规则类型 regex-正则匹配 prompt-模型提示词 image-图片",
    )
    sample_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="案例文本/抽取样例",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
        comment="排序号",
    )
    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="状态 1-启用 0-停用",
    )