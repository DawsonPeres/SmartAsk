"""文件处理任务 ORM 模型：切分/抽取双线中间模块。

任务（FileProcessTask）位于「文件管理」与「切分/抽取审核」之间，
- task_type="cut"：切分线，产出切分暂存待切分审核
- task_type="extract"：抽取线，产出抽取结果待抽取审核

抽取线任务绑定 schema 链路（link_code）与链路概念（concepts），
并指定抽取规则模板（extract_template）；切分线任务指定切分规则（split_rule）。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.connectors.mysql import Base
from app.models.base import AuditEntity


class FileProcessTask(Base, AuditEntity):
    """文件处理任务。task_id 为字符串主键（无 id 自增列）。"""

    __tablename__ = "file_process_task"

    task_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="任务ID（字符串主键）",
    )
    task_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        index=True,
        comment="线类型 cut-切分线 extract-抽取线",
    )
    task_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="任务名称（默认文件名+时间戳）",
    )
    disambiguation: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="消歧项（抽取任务创建时必填）",
    )
    file_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="关联文件ID",
    )
    plan_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="流水线计划ID（同一文件同批任务共享）",
    )
    seq: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=1,
        comment="流水线内序号",
    )
    next_task_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="流水线下一任务ID（当前完成且通过后自动创建）",
    )
    link_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="关联schema链路编码（抽取线必填）",
    )
    link_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="链路名称快照（主链路）",
    )
    link_codes: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        comment="链路编码列表（可多选）",
    )
    concepts: Mapped[list | None] = mapped_column(
        JSON,
        nullable=True,
        comment="链路概念编码列表快照",
    )
    split_rule: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        default="auto",
        server_default=text("'auto'"),
        comment="切分规则 h1/h2/auto/regex",
    )
    split_template: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="切分规则模板编码（rule_category=cut）",
    )
    extract_template: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="抽取规则模板编码（抽取线必填）",
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
        comment="任务状态 pending/processing/done/failed/stopped",
    )
    stage: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        comment="当前阶段 parse/cut/extract/review",
    )
    progress: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="各阶段进度百分比 {parse:100, cut:50}",
    )
    error_msg: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="失败原因",
    )
    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="任务文件摘要",
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="开始时间",
    )
    stopped_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="停止时间",
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        comment="完成时间",
    )
