"""图谱迁移日志 ORM 模型：记录 V 前缀 Schema 迁移脚本执行历史。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class MigrationLog(Base):
    """迁移日志。id 为 BigInteger 自增主键。"""

    __tablename__ = "graph_migration_log"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    script_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="迁移脚本名（V 前缀）",
    )
    version: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="版本号（V 前缀后的数字部分）",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="applied",
        server_default=text('"applied"'),
        comment="状态 applied/failed",
    )
    script_content: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="脚本内容",
    )
    error_msg: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="失败原因",
    )
    applied_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text('CURRENT_TIMESTAMP'),
        comment="执行时间",
    )
    create_by: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="操作人ID",
    )

