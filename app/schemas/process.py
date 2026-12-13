"""文件处理任务（切分/抽取双线）请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProcessTaskStartCutReq(BaseModel):
    """发起切分任务请求。"""

    file_id: str = Field(description="文件ID（必填）")
    task_name: str | None = Field(default=None, description="任务名称（默认文件名+时间戳）")
    split_rule: str = Field(default="auto", description="切分规则 h1/h2/auto")
    split_template: str | None = Field(default=None, description="切分规则模板编码（rule_category=cut）")
    link_code: str | None = Field(default=None, description="可选 schema 链路编码（兼容单值）")
    link_codes: list[str] | None = Field(default=None, description="schema 链路编码列表（可多选）")


class ProcessTaskStartExtractReq(BaseModel):
    """发起抽取任务请求。"""

    file_id: str = Field(description="文件ID（必填）")
    task_name: str | None = Field(default=None, description="任务名称（默认文件名+时间戳）")
    disambiguation: str | None = Field(default=None, description="消歧项（抽取任务必填）")
    link_code: str | None = Field(default=None, description="schema 链路编码（兼容单值）")
    link_codes: list[str] | None = Field(default=None, description="schema 链路编码列表（可多选，必填其一）")
    extract_template: str = Field(description="抽取规则模板编码（必填）")


class ProcessPlanCreateReq(BaseModel):
    """创建文件级流水线计划请求。"""

    file_id: str = Field(description="文件ID（必填）")
    task_name: str | None = Field(default=None, description="任务名称（默认文件名+时间戳）")
    disambiguation: str | None = Field(default=None, description="消歧项（计划含抽取时必填）")
    steps: list[str] = Field(description="任务类型序列，如 ['cut','extract']")
    split_rule: str = Field(default="auto", description="切分规则 h1/h2/auto")
    split_template: str | None = Field(default=None, description="切分规则模板编码（可选）")
    link_code: str | None = Field(default=None, description="链路编码（兼容单值）")
    link_codes: list[str] | None = Field(default=None, description="链路编码列表（可多选，计划含抽取时必填其一）")
    extract_template: str | None = Field(default=None, description="抽取模板编码（计划含抽取时必填）")


class ProcessTaskResp(BaseModel):
    """处理任务响应。"""

    task_id: str = Field(description="任务ID")
    task_type: str = Field(description="线类型 cut-切分 extract-抽取")
    task_name: str | None = Field(default=None, description="任务名称")
    disambiguation: str | None = Field(default=None, description="消歧项")
    summary: str | None = Field(default=None, description="任务文件摘要")
    file_id: str = Field(description="文件ID")
    file_name: str | None = Field(default=None, description="文件名")
    link_code: str | None = Field(default=None, description="链路编码（主链路）")
    link_name: str | None = Field(default=None, description="链路名称")
    link_codes: list[str] = Field(default_factory=list, description="链路编码列表（可多选）")
    concepts: list[str] = Field(default_factory=list, description="链路概念编码列表")
    split_rule: str | None = Field(default=None, description="切分规则")
    split_template: str | None = Field(default=None, description="切分模板编码")
    extract_template: str | None = Field(default=None, description="抽取模板编码")
    status: str = Field(description="任务状态 pending/processing/done/failed/stopped")
    stage: str | None = Field(default=None, description="当前阶段")
    progress: dict = Field(default_factory=dict, description="各阶段进度百分比")
    error_msg: str | None = Field(default=None, description="失败原因")
    started_at: datetime | None = Field(default=None, description="开始时间")
    stopped_at: datetime | None = Field(default=None, description="停止时间")
    finished_at: datetime | None = Field(default=None, description="完成时间")
    create_at: datetime | None = Field(default=None, description="创建时间")


class ProcessTaskProgressResp(BaseModel):
    """任务进度响应。"""

    task_id: str = Field(description="任务ID")
    task_type: str = Field(description="线类型")
    file_id: str = Field(description="文件ID")
    status: str = Field(description="任务状态")
    stage: str | None = Field(default=None, description="当前阶段")
    progress: dict = Field(default_factory=dict, description="各阶段进度")
