"""文件信息 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.core.constants import FileStatus, FileType
from app.models.base import AuditEntity


class FileInfo(Base, AuditEntity):
    """文件信息表。file_id 为字符串主键（无 id 自增列，数据库表定义如此）。"""

    __tablename__ = "file_info"

    file_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="文件ID（字符串主键）",
    )
    directory_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="所属目录ID",
    )
    file_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="存储文件名",
    )
    original_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="原始文件名",
    )
    file_size: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=text('0'),
        comment="文件大小（字节）",
    )
    file_type: Mapped[FileType] = mapped_column(
        String(32),
        nullable=False,
        comment="文件类型 docx/pdf/image",
    )
    file_md5: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="文件MD5",
    )
    file_path: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="文件存储路径",
    )
    file_url: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
        comment="文件访问URL",
    )
    knowledge_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="所属知识库ID",
    )
    entity_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="抽取实体ID（FileExtractionEntity.entity_id）",
    )
    action: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2,
        server_default=text('2'),
        comment="处理动作 0-入图 1-入库 2-普通",
    )
    status: Mapped[FileStatus] = mapped_column(
        String(32),
        nullable=False,
        default=FileStatus.UPLOADING.value,
        server_default=text('"uploading"'),
        comment="文件状态 uploading/slicing/extracting/importing/done/failed",
    )
    full_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="全文摘要",
    )
    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="状态原因/失败原因",
    )
    extract_category: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="抽取分类",
    )
    split_category: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="切分分类",
    )
    custom_tags: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="自定义标签（JSON）",
    )