"""文件抽取：实体 / 属性 / 关系 / 概念 / 图片 / 表格 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Text, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.core.constants import ReviewStatus


class FileExtractionEntity(Base):
    """抽取实体。entity_id 为字符串主键。"""

    __tablename__ = "file_extraction_entity"

    entity_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="实体ID（字符串主键）",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属文件ID",
    )
    concept_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="所属概念ID（FileExtractionConcept.concept_id）",
    )
    entity_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="实体名称",
    )
    tag: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="实体标签",
    )
    disambiguation: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="实体消歧项（继承自任务）",
    )
    synonyms: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="同义词（JSON）",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="实体描述",
    )
    img_url: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="图片URL",
    )
    video_url: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="视频URL",
    )
    fragment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="片段/证据文本",
    )
    conflict_status: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        default="none",
        server_default="none",
        comment="冲突状态 none/conflict/merged/deleted",
    )
    conflict_with: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="冲突的已有实体名",
    )
    review_status: Mapped[ReviewStatus] = mapped_column(
        String(32),
        nullable=False,
        default=ReviewStatus.PENDING.value,
        server_default=text('"pending"'),
        comment="审核状态 pending/approved/rejected",
    )
    reject_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="驳回原因",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )
    update_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),
        comment="更新时间",
    )

    __table_args__ = (
        Index('idx_ext_entity_file', 'file_id'),
        Index('idx_ext_entity_concept', 'concept_id'),
    )


class FileExtractionAttribute(Base):
    """抽取实体属性。id 为 BigInteger 自增主键。"""

    __tablename__ = "file_extraction_attribute"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    entity_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属实体ID",
    )
    attr_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="属性名",
    )
    attr_type: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="属性类型",
    )
    attr_value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="属性值",
    )
    source_chunk_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="来源切片ID",
    )
    review_status: Mapped[ReviewStatus] = mapped_column(
        String(32),
        nullable=False,
        default=ReviewStatus.PENDING.value,
        server_default=text('"pending"'),
        comment="审核状态 pending/approved/rejected",
    )
    reject_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="驳回原因",
    )


class FileExtractionRelation(Base):
    """抽取实体关系。relation_id 为字符串主键。"""

    __tablename__ = "file_extraction_relation"

    relation_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="关系ID（字符串主键）",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属文件ID",
    )
    relation_from: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="源实体ID",
    )
    relation_from_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="源实体名称",
    )
    relation_to: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="目标实体ID",
    )
    relation_to_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="目标实体名称",
    )
    relation_type: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="关系类型",
    )
    relation_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="关系名称",
    )
    source_chunk_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="来源切片ID",
    )
    review_status: Mapped[ReviewStatus] = mapped_column(
        String(32),
        nullable=False,
        default=ReviewStatus.PENDING.value,
        server_default=text('"pending"'),
        comment="审核状态 pending/approved/rejected",
    )
    reject_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="驳回原因",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )
    update_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),
        comment="更新时间",
    )

    __table_args__ = (
        Index('idx_ext_relation_file', 'file_id'),
        Index('idx_ext_relation_from', 'relation_from'),
        Index('idx_ext_relation_to', 'relation_to'),
    )


class FileExtractionConcept(Base):
    """抽取概念。concept_id 为字符串主键。"""

    __tablename__ = "file_extraction_concept"

    concept_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="概念ID（字符串主键）",
    )
    concept_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="概念名称",
    )
    parent_concept_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="父概念ID",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="概念描述",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )
    update_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),
        comment="更新时间",
    )


class FileExtractionImage(Base):
    """抽取图片。id 为 BigInteger 自增主键。"""

    __tablename__ = "file_extraction_image"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属文件ID",
    )
    entity_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="所属实体ID",
    )
    image_url: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
        comment="图片URL",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )


class FileExtractionTable(Base):
    """抽取表格。id 为 BigInteger 自增主键。"""

    __tablename__ = "file_extraction_table"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属文件ID",
    )
    chunk_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="所属切片ID",
    )
    table_content: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="表格内容（JSON）",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="创建时间",
    )