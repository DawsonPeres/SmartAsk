"""Neo4j Schema 管理相关请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AttributeDef(BaseModel):
    """实体属性定义。"""

    attribute_name: str = Field(description="属性名")
    attribute_type: str = Field(default="string", description="属性类型")
    required: bool = Field(default=False, description="是否必填")
    description: str | None = Field(default=None, description="属性说明")


class EntityTypeCreateReq(BaseModel):
    """新增实体类型请求。"""

    type_name: str = Field(description="类型名称")
    type_code: str = Field(description="类型编码")
    description: str | None = Field(default=None, description="类型说明")
    attributes: list[AttributeDef] = Field(default_factory=list, description="属性定义列表")


class RelationTypeCreateReq(BaseModel):
    """新增关系类型请求。"""

    relation_name: str = Field(description="关系名称")
    relation_code: str = Field(description="关系编码")
    from_type: str = Field(description="起始实体类型")
    to_type: str = Field(description="目标实体类型")
    description: str | None = Field(default=None, description="关系说明")


class SchemaMappingReq(BaseModel):
    """数据表字段到图谱 Schema 的映射请求。"""

    source_table: str = Field(description="源数据表")
    source_field: str = Field(description="源字段")
    target_concept: str = Field(description="目标概念/实体类型")
    target_property: str = Field(description="目标属性")
    mapping_rule: str | None = Field(default=None, description="映射规则")


class EntityTypeResp(BaseModel):
    """实体类型响应。"""

    entity_type_id: str = Field(description="实体类型 ID")
    type_name: str = Field(description="类型名称")
    type_code: str = Field(description="类型编码")
    description: str | None = Field(default=None, description="类型说明")
    attributes: list[AttributeDef] = Field(default_factory=list, description="属性定义列表")


class RelationTypeResp(BaseModel):
    """关系类型响应。"""

    relation_type_id: str = Field(description="关系类型 ID")
    relation_name: str = Field(description="关系名称")
    relation_code: str = Field(description="关系编码")
    from_type: str = Field(description="起始实体类型")
    to_type: str = Field(description="目标实体类型")
    description: str | None = Field(default=None, description="关系说明")


class SchemaResp(BaseModel):
    """Schema 全量响应。"""

    entity_types: list[EntityTypeResp] = Field(default_factory=list, description="实体类型列表")
    relation_types: list[RelationTypeResp] = Field(default_factory=list, description="关系类型列表")


class SchemaUpdateReq(BaseModel):
    """Schema 更新请求（字段均可选，按需更新）。"""

    type_name: str | None = Field(default=None, description="类型名称")
    type_code: str | None = Field(default=None, description="类型编码")
    description: str | None = Field(default=None, description="类型说明")
    attributes: list[AttributeDef] | None = Field(default=None, description="属性定义列表")
    relation_name: str | None = Field(default=None, description="关系名称")
    relation_code: str | None = Field(default=None, description="关系编码")
    from_type: str | None = Field(default=None, description="起始实体类型")
    to_type: str | None = Field(default=None, description="目标实体类型")


# ===================== Schema 链路 =====================

class LinkCreateReq(BaseModel):
    """新增 schema 链路请求。"""

    link_code: str = Field(description="链路编码（唯一）")
    link_name: str = Field(description="链路名称")
    link_order: list[str] = Field(description="链路有序概念编码列表")
    description: str | None = Field(default=None, description="链路说明")


class LinkUpdateReq(BaseModel):
    """更新 schema 链路请求（字段均可选）。"""

    link_name: str | None = Field(default=None, description="链路名称")
    link_order: list[str] | None = Field(default=None, description="链路有序概念编码列表")
    description: str | None = Field(default=None, description="链路说明")
    status: int | None = Field(default=None, ge=0, le=1, description="状态 1-启用 0-停用")


class LinkResp(BaseModel):
    """链路响应。"""

    link_id: int = Field(description="链路 ID")
    link_code: str = Field(description="链路编码")
    link_name: str = Field(description="链路名称")
    description: str | None = Field(default=None, description="链路说明")
    link_order: list[str] = Field(default_factory=list, description="链路有序概念编码列表")
    status: int = Field(description="状态 1-启用 0-停用")
    create_at: datetime | None = Field(default=None, description="创建时间")
    update_at: datetime | None = Field(default=None, description="更新时间")


class LinkConceptAttr(BaseModel):
    """链路中概念的属性定义。"""

    attribute_name: str = Field(description="属性名")
    attribute_type: str = Field(default="string", description="属性类型")
    value_domain: str | None = Field(default=None, description="值域")
    edge_attributes: str | None = Field(default=None, description="边属性")


class LinkConcept(BaseModel):
    """链路中一个概念。"""

    type_code: str = Field(description="概念编码")
    type_name: str = Field(description="概念名称")
    description: str | None = Field(default=None, description="概念说明")
    attributes: list[LinkConceptAttr] = Field(default_factory=list, description="概念属性列表")


class LinkDetailResp(BaseModel):
    """链路详情响应（链路 + 有序概念列表）。"""

    link: LinkResp = Field(description="链路信息")
    concepts: list[LinkConcept] = Field(default_factory=list, description="链路有序概念列表（含属性）")
