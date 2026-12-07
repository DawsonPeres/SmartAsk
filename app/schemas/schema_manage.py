"""Neo4j Schema 管理相关请求与响应模型。"""
from __future__ import annotations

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
