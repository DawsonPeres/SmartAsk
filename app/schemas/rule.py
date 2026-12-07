"抽取规则配置化相关请求与响应模型。"
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


RULE_TYPES = ("regex", "prompt", "image")
RULE_CATEGORIES = ("extract", "cut")


def _validate_rule_type(value: str | None) -> str | None:
    """校验规则类型，非法值抛 ValueError。"""
    if value is None:
        return None
    v = str(value).strip()
    if v and v not in RULE_TYPES:
        raise ValueError(f"rule_type 只能为 regex/prompt/image，当前: {v}")
    return v or None


def _validate_rule_category(value: str | None) -> str | None:
    """校验规则类别（extract/cut），非法值抛 ValueError。"""
    if value is None:
        return None
    v = str(value).strip()
    if v and v not in RULE_CATEGORIES:
        raise ValueError(f"rule_category 只能为 extract/cut，当前: {v}")
    return v or None


class RuleTemplateCreateReq(BaseModel):
    """创建抽取规则模板请求。"""

    template_code: str = Field(description="模板编码（唯一）")
    template_name: str = Field(description="模板名称")
    rule_category: str = Field(default="extract", description="规则类别 extract-抽取规则 cut-切分规则")
    description: str | None = Field(default=None, description="模板说明")


class RuleTemplateUpdateReq(BaseModel):
    """更新抽取规则模板请求（字段均可选）。"""

    template_name: str | None = Field(default=None, description="模板名称")
    rule_category: str | None = Field(default=None, description="规则类别 extract/cut")
    description: str | None = Field(default=None, description="模板说明")
    status: int | None = Field(default=None, ge=0, le=1, description="状态 1-启用 0-停用")


class RuleTemplateResp(BaseModel):
    """抽取规则模板响应。"""

    template_code: str = Field(description="模板编码")
    template_name: str = Field(description="模板名称")
    rule_category: str = Field(default="extract", description="规则类别 extract-抽取规则 cut-切分规则")
    description: str | None = Field(default=None, description="模板说明")
    status: int = Field(description="状态 1-启用 0-停用")
    version: int = Field(description="版本号")
    create_at: datetime | None = Field(default=None, description="创建时间")
    update_at: datetime | None = Field(default=None, description="更新时间")


class RuleItemCreateReq(BaseModel):
    """新增抽取规则项请求。"""

    template_code: str = Field(description="所属模板编码")
    link_code: str | None = Field(default=None, description="所属 schema 链路编码")
    link_name: str | None = Field(default=None, description="schema 链路名称")
    entity_type: str = Field(description="抽取要素（实体类型）")
    entity_type_code: str | None = Field(default=None, description="关联 schema 实体类型编码")
    attr_name: str | None = Field(default=None, description="属性名")
    rule_text: str | None = Field(default=None, description="抽取规则")
    new_rule_text: str | None = Field(default=None, description="新的抽取规则")
    supplement_rule: str | None = Field(default=None, description="补充抽取规则")
    process_mode: str | None = Field(default=None, description="处理方式")
    rule_type: str | None = Field(default=None, description="规则类型 regex/prompt/image")
    sample_text: str | None = Field(default=None, description="案例文本/抽取样例")
    sort_order: int = Field(default=0, description="排序号")

    @property
    def rule_type_validated(self) -> str | None:
        """返回校验后的 rule_type。"""
        return _validate_rule_type(self.rule_type)


class RuleItemUpdateReq(BaseModel):
    """更新抽取规则项请求（字段均可选）。"""

    link_code: str | None = Field(default=None, description="所属 schema 链路编码")
    link_name: str | None = Field(default=None, description="schema 链路名称")
    entity_type: str | None = Field(default=None, description="抽取要素（实体类型）")
    entity_type_code: str | None = Field(default=None, description="关联 schema 实体类型编码")
    attr_name: str | None = Field(default=None, description="属性名")
    rule_text: str | None = Field(default=None, description="抽取规则")
    new_rule_text: str | None = Field(default=None, description="新的抽取规则")
    supplement_rule: str | None = Field(default=None, description="补充抽取规则")
    process_mode: str | None = Field(default=None, description="处理方式")
    rule_type: str | None = Field(default=None, description="规则类型 regex/prompt/image")
    sample_text: str | None = Field(default=None, description="案例文本/抽取样例")
    sort_order: int | None = Field(default=None, description="排序号")
    status: int | None = Field(default=None, ge=0, le=1, description="状态 1-启用 0-停用")

    @property
    def rule_type_validated(self) -> str | None:
        """返回校验后的 rule_type。"""
        return _validate_rule_type(self.rule_type)


class RuleItemResp(BaseModel):
    """抽取规则项响应。"""

    id: int = Field(description="规则项 ID")
    template_code: str = Field(description="所属模板编码")
    link_code: str | None = Field(default=None, description="所属 schema 链路编码")
    link_name: str | None = Field(default=None, description="schema 链路名称")
    entity_type: str = Field(description="抽取要素（实体类型）")
    entity_type_code: str | None = Field(default=None, description="关联 schema 实体类型编码")
    attr_name: str | None = Field(default=None, description="属性名")
    rule_text: str | None = Field(default=None, description="抽取规则")
    new_rule_text: str | None = Field(default=None, description="新的抽取规则")
    supplement_rule: str | None = Field(default=None, description="补充抽取规则")
    process_mode: str | None = Field(default=None, description="处理方式")
    rule_type: str | None = Field(default=None, description="规则类型 regex/prompt/image")
    sample_text: str | None = Field(default=None, description="案例文本/抽取样例")
    sort_order: int = Field(description="排序号")
    status: int = Field(description="状态 1-启用 0-停用")
    create_at: datetime | None = Field(default=None, description="创建时间")
    update_at: datetime | None = Field(default=None, description="更新时间")


class RuleTemplateDetailResp(BaseModel):
    """抽取规则模板详情响应（模板 + 规则项列表）。"""

    template: RuleTemplateResp = Field(description="模板信息")
    items: list[RuleItemResp] = Field(default_factory=list, description="规则项列表（按 sort_order 升序）")


class RuleImportResp(BaseModel):
    """xlsx 规则导入结果响应。"""

    template_code: str = Field(description="模板编码")
    imported_count: int = Field(description="导入/更新条数")
    skipped_count: int = Field(description="跳过条数")
