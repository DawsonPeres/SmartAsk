"""知识图谱检索相关请求与响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.extraction import EntityItem, RelationItem


class EntitySearchReq(BaseModel):
    """实体搜索请求。"""

    entities: list[str] = Field(description="查询实体列表")
    depth: int = Field(default=2, ge=0, le=10, description="图遍历深度")
    top_k: int = Field(default=20, ge=1, le=100, description="返回结果数量上限")


class TripleItem(BaseModel):
    """三元组项。"""

    from_: str = Field(alias="from", description="头实体")
    relation: str = Field(description="关系")
    to: str = Field(description="尾实体")

    model_config = ConfigDict(populate_by_name=True)


class EntitySearchResp(BaseModel):
    """实体搜索响应。"""

    triples: list[TripleItem] = Field(default_factory=list, description="三元组列表")
    total: int = Field(default=0, description="三元组总数")
    entities: list[str] = Field(default_factory=list, description="关联实体列表")


class VectorSearchReq(BaseModel):
    """向量检索请求。"""

    question: str = Field(description="问题文本")
    entity_list: list[str] = Field(default_factory=list, description="相关实体列表")
    top_k: int = Field(default=10, ge=1, le=100, description="返回结果数量上限")


class ChunkItem(BaseModel):
    """向量检索片段项。"""

    chunk_id: str = Field(description="片段 ID")
    content: str = Field(description="片段内容")
    score: float = Field(default=0.0, description="相似度得分")
    doc_id: str | None = Field(default=None, description="所属文档 ID")
    page: int | None = Field(default=None, description="所在页码")


class VectorSearchResp(BaseModel):
    """向量检索响应。"""

    chunks: list[ChunkItem] = Field(default_factory=list, description="片段列表")
    total: int = Field(default=0, description="片段总数")


class RerankReq(BaseModel):
    """重排序请求。"""

    query: str = Field(description="查询文本")
    documents: list[str] = Field(description="待重排文档列表")
    top_k: int = Field(default=10, ge=1, le=100, description="返回结果数量上限")


class RerankResultItem(BaseModel):
    """重排序结果项。"""

    index: int = Field(description="原文索引")
    text: str = Field(description="文本内容")
    score: float = Field(description="重排得分")


class RerankResp(BaseModel):
    """重排序响应。"""

    results: list[RerankResultItem] = Field(default_factory=list, description="重排结果列表")
    total: int = Field(default=0, description="结果总数")


class GraphResp(BaseModel):
    """子图查询响应。"""

    entities: list[EntityItem] = Field(default_factory=list, description="实体列表")
    relations: list[RelationItem] = Field(default_factory=list, description="关系列表")
    has_next_page: bool = Field(default=False, description="是否还有下一页")


class EntityMatchingReq(BaseModel):
    """实体对齐匹配请求。"""

    match_fields: list[str] = Field(description="参与匹配的字段列表")
