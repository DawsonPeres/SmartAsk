"""文件处理任务日志 ORM 模型。

记录切分/抽取任务各阶段（文件前处理/切分中/抽取中/整理中/入库中等）的
执行日志（info/warning/error），供进度展示与问题排查。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base


class FileProcessLog(Base):
    """文件处理任务日志。log_id 为字符串主键。"""

    __tablename__ = "file_process_log"

    log_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="日志ID（字符串主键）",
    )
    task_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="关联处理任务ID",
    )
    file_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="关联文件ID",
    )
    stage: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        comment="阶段 preprocess/cut/extract/organize/import/embed_upload",
    )
    level: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="info",
        server_default="info",
        comment="级别 info/warning/error",
    )
    message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="日志内容",
    )
    create_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default="CURRENT_TIMESTAMP",
        comment="创建时间",
    )
    is_deleted: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="逻辑删除标记 0-正常 1-已删除",
    )
