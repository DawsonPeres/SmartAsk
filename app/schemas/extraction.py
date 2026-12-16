"""实体/关系抽取相关请求与响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class EntityAttributeItem(BaseModel):
    """实体属性项。"""

    name: str = Field(description="属性名")
    value: str = Field(description="属性值")


class EntityItem(BaseModel):
    """实体列表项。"""

    entity_id: str = Field(description="实体 ID")
    entity_name: str = Field(description="实体名称")
    tag: str = Field(description="实体标签/类型")
    synonyms: list[str] = Field(default_factory=list, description="同义词列表")
    desc: str | None = Field(default=None, description="实体描述")
    img_url: str | None = Field(default=None, description="图片 URL")
    video_url: str | None = Field(default=None, description="视频 URL")
    fragment: str | None = Field(default=None, description="来源文本片段")


class EntityDetailResp(BaseModel):
    """实体详情响应。"""

    entity_id: str = Field(description="实体 ID")
    name: str = Field(description="实体名称")
    tag: str = Field(description="实体标签/类型")
    desc: str | None = Field(default=None, description="实体描述")
    synonyms: list[str] = Field(default_factory=list, description="同义词列表")
    attributes: list[EntityAttributeItem] = Field(default_factory=list, description="实体属性列表")


class EntityCreateReq(BaseModel):
    """新增实体请求。"""

    concept: str = Field(description="所属概念/知识库概念")
    entity_name: str = Field(description="实体名称")
    fragment: str = Field(description="来源文本片段")
    synonyms: list[str] = Field(default_factory=list, description="同义词列表")
    desc: str | None = Field(default=None, description="实体描述")
    tag: str = Field(description="实体标签/类型")


class EntityUpdateReq(BaseModel):
    """更新实体请求。"""

    entity_name: str | None = Field(default=None, description="实体名称")
    tag: str | None = Field(default=None, description="实体标签/类型")
    img_url: str | None = Field(default=None, description="图片 URL")
    video_url: str | None = Field(default=None, description="视频 URL")
    desc: str | None = Field(default=None, description="实体描述")
    synonyms: list[str] | None = Field(default=None, description="同义词列表")


class RelationItem(BaseModel):
    """关系列表项。"""

    relation_id: str = Field(description="关系 ID")
    from_: str = Field(alias="from", description="起始实体 ID/名称")
    relation: str = Field(description="关系类型")
    to: str = Field(description="目标实体 ID/名称")

    model_config = ConfigDict(populate_by_name=True)


class RelationUpdateReq(BaseModel):
    """更新关系请求。"""

    from_: str = Field(alias="from", description="起始实体 ID/名称")
    relation: str = Field(description="关系类型")
    to: str = Field(description="目标实体 ID/名称")

    model_config = ConfigDict(populate_by_name=True)


class ConflictItem(BaseModel):
    """抽取冲突项。"""

    exist: str = Field(description="已存在的实体/关系")
    new: str = Field(description="新抽取的实体/关系")


class SummaryResp(BaseModel):
    """抽取摘要响应。"""

    basic: str = Field(description="基础信息摘要")
    entity: str = Field(description="实体摘要")
    abstract: str = Field(description="文档摘要")


class ConceptResp(BaseModel):
    """概念响应。"""

    concept_id: str = Field(description="概念 ID")
    concept_name: str = Field(description="概念名称")


class PendingExportCountResp(BaseModel):
    """待审核抽取结果统计。"""

    entity_count: int = Field(description="待审核实体数")
    relation_count: int = Field(description="待审核关系数")
    attribute_count: int = Field(description="待审核属性数")
    total: int = Field(description="总数")


class EntityAttributesUpdateReq(BaseModel):
    """更新实体属性请求（全量替换）。"""

    attributes: list[dict] = Field(default_factory=list, description="属性列表 [{name, value, type?}]")
