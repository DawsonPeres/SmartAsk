"""文件切片 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.core.constants import ReviewStatus


class FileSlice(Base):
    """文件切片。slice_id 为字符串主键，不入库审计字段。"""

    __tablename__ = "file_slice"

    slice_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="切片ID（字符串主键）",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="所属文件ID",
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="切片序号",
    )
    chunk_content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="切片内容",
    )
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="页码",
    )
    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="切片摘要",
    )
    keywords: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="关键词（JSON）",
    )
    chunk_location: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="切片位置信息（JSON）",
    )
    chunk_vector: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="切片向量（JSON）",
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
        Index('idx_file_slice_file_chunk', 'file_id', 'chunk_index'),
    )