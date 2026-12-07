"""CSV/JSON 导出服务：实体 / 关系 / 切片 数据导出。

- 导出实体：file_extraction_entity（可按文件或知识库过滤）
- 导出关系：file_extraction_relation（可按文件或知识库过滤）
- 导出切片：file_slice（按文件过滤）
- 格式支持 csv / json，返回 (content_bytes, file_name, row_count)
"""
from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models.extraction import FileExtractionEntity, FileExtractionRelation
from app.models.file_info import FileInfo
from app.models.file_slice import FileSlice

logger: logging.Logger = get_logger("services.csv_export")

# 各导出类型对应的列定义
ENTITY_COLUMNS: list[tuple[str, str]] = [
    ("entity_id", "实体ID"),
    ("entity_name", "实体名称"),
    ("tag", "实体类型"),
    ("synonyms", "同义词"),
    ("description", "描述"),
    ("fragment", "来源片段"),
    ("review_status", "审核状态"),
]
RELATION_COLUMNS: list[tuple[str, str]] = [
    ("relation_id", "关系ID"),
    ("relation_from", "源实体ID"),
    ("relation_from_name", "源实体名称"),
    ("relation_type", "关系类型"),
    ("relation_to", "目标实体ID"),
    ("relation_to_name", "目标实体名称"),
    ("source_chunk_id", "来源切片ID"),
    ("review_status", "审核状态"),
]
SLICE_COLUMNS: list[tuple[str, str]] = [
    ("slice_id", "切片ID"),
    ("file_id", "文件ID"),
    ("chunk_index", "切片序号"),
    ("chunk_content", "切片内容"),
    ("page_number", "页码"),
    ("summary", "摘要"),
    ("keywords", "关键词"),
    ("review_status", "审核状态"),
]


def _json_dumps(value: Any) -> str:
    """JSON 值安全序列化（None → 空串）。"""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _build_csv(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> bytes:
    """按列定义生成 CSV 字节流（utf-8-sig，Excel 兼容）。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([title for _, title in columns])
    for row in rows:
        writer.writerow([_json_dumps(row.get(key)) for key, _ in columns])
    return buffer.getvalue().encode("utf-8-sig")


def _build_json(rows: list[dict[str, Any]]) -> bytes:
    """生成 JSON 字节流（ensure_ascii=False，保留中文）。"""
    return json.dumps(rows, ensure_ascii=False, default=str).encode("utf-8")


def _default_file_name(export_type: str, format: str) -> str:
    """生成默认文件名：{type}_{yyyymmdd_HHMMSS}.{format}。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = "json" if format == "json" else "csv"
    prefix = "entities" if export_type == "entities" else "relations" if export_type == "relations" else "slices"
    return f"{prefix}_{stamp}.{suffix}"


class CsvService:
    """CSV/JSON 导出服务。"""

    def __init__(self, db: Session | None = None) -> None:
        self.db: Session = db or SessionLocal()

    def export_entities(self, file_id: str | None = None, knowledge_id: int | None = None, review_status: str | None = None) -> tuple[bytes, int]:
        """导出实体数据。返回 (csv_bytes, row_count)。review_status 可过滤（如 pending）。"""
        rows = self._load_entity_rows(file_id, knowledge_id, review_status)
        return _build_csv(rows, ENTITY_COLUMNS), len(rows)

    def export_relations(self, file_id: str | None = None, knowledge_id: int | None = None, review_status: str | None = None) -> tuple[bytes, int]:
        """导出关系数据。返回 (csv_bytes, row_count)。review_status 可过滤（如 pending）。"""
        rows = self._load_relation_rows(file_id, knowledge_id, review_status)
        return _build_csv(rows, RELATION_COLUMNS), len(rows)

    def export_slices(self, file_id: str) -> tuple[bytes, int]:
        """导出切片数据。返回 (csv_bytes, row_count)。"""
        if not file_id:
            raise NotFoundError("导出切片必须指定 file_id")
        self._check_file(file_id)
        rows = list(self.db.scalars(
            select(FileSlice)
            .where(FileSlice.file_id == file_id)
            .order_by(FileSlice.chunk_index)
        ).all())
        data = [self._slice_to_dict(s) for s in rows]
        return _build_csv(data, SLICE_COLUMNS), len(data)

    def export(self, export_type: str, file_id: str | None = None,
               knowledge_id: int | None = None, format: str = "csv") -> tuple[bytes, str, int]:
        """统一导出入口。

        参数：
        - export_type: "entities" | "relations" | "slices"
        - file_id: 文件 ID（导出切片时必填）
        - knowledge_id: 知识库 ID（导出实体/关系时可选）
        - format: "csv" | "json"

        返回 (content_bytes, file_name, row_count)。
        """
        if export_type not in ("entities", "relations", "slices"):
            raise NotFoundError(f"不支持的导出类型: {export_type}")
        if format not in ("csv", "json"):
            raise NotFoundError(f"不支持的导出格式: {format}")

        if export_type == "entities":
            rows = self._load_entity_rows(file_id, knowledge_id)
            content = _build_csv(rows, ENTITY_COLUMNS) if format == "csv" else _build_json(rows)
        elif export_type == "relations":
            rows = self._load_relation_rows(file_id, knowledge_id)
            content = _build_csv(rows, RELATION_COLUMNS) if format == "csv" else _build_json(rows)
        else:
            if not file_id:
                raise NotFoundError("导出切片必须指定 file_id")
            self._check_file(file_id)
            slices = list(self.db.scalars(
                select(FileSlice).where(FileSlice.file_id == file_id).order_by(FileSlice.chunk_index)
            ).all())
            rows = [self._slice_to_dict(s) for s in slices]
            content = _build_csv(rows, SLICE_COLUMNS) if format == "csv" else _build_json(rows)

        file_name = _default_file_name(export_type, format)
        return content, file_name, len(rows)

    def export_pending(self, file_id: str, format: str = "csv") -> tuple[bytes, str, int]:
        """导出指定文档待审核（review_status=pending）的抽取结果。

        一个文件包含三类数据：实体 / 关系 / 属性，用"数据类型"列区分。
        供无前端页面时线下审核抽取结果。

        Args:
            file_id: 文档 ID。
            format: "csv" | "json"。

        Returns:
            (content_bytes, file_name, row_count)。
        """
        self._check_file(file_id)
        if format not in ("csv", "json"):
            raise NotFoundError(f"不支持的导出格式: {format}")

        entities = self._load_entity_rows(file_id, None, review_status="pending")
        relations = self._load_relation_rows(file_id, None, review_status="pending")
        attributes = self._load_pending_attributes(file_id)

        # 统一列：数据类型 + 公共字段
        rows: list[dict[str, Any]] = []
        for e in entities:
            rows.append({
                "data_type": "entity",
                "entity_id": e.get("entity_id", ""),
                "entity_name": e.get("entity_name", ""),
                "tag": e.get("tag", ""),
                "synonyms": e.get("synonyms", ""),
                "description": e.get("description", ""),
                "fragment": e.get("fragment", ""),
                "review_status": e.get("review_status", ""),
            })
        for r in relations:
            rows.append({
                "data_type": "relation",
                "entity_id": r.get("relation_id", ""),
                "entity_name": f"{r.get('relation_from_name', '')} -[{r.get('relation_type', '')}]-> {r.get('relation_to_name', '')}",
                "tag": r.get("relation_type", ""),
                "synonyms": "",
                "description": "",
                "fragment": r.get("source_chunk_id", ""),
                "review_status": r.get("review_status", ""),
            })
        for a in attributes:
            rows.append({
                "data_type": "attribute",
                "entity_id": a.get("entity_id", ""),
                "entity_name": a.get("attr_name", ""),
                "tag": a.get("attr_type", ""),
                "synonyms": "",
                "description": a.get("attr_value", ""),
                "fragment": a.get("source_chunk_id", ""),
                "review_status": a.get("review_status", ""),
            })

        if format == "json":
            content = _build_json(rows)
        else:
            columns = [
                ("data_type", "数据类型"),
                ("entity_id", "ID"),
                ("entity_name", "名称"),
                ("tag", "类型"),
                ("synonyms", "同义词/关系"),
                ("description", "描述/属性值"),
                ("fragment", "来源"),
                ("review_status", "审核状态"),
            ]
            content = _build_csv(rows, columns)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"pending_extraction_{file_id}_{stamp}.{format}"
        return content, file_name, len(rows)

    def count_pending(self, file_id: str) -> dict[str, Any]:
        """统计指定文档待审核数据的数量。"""
        self._check_file(file_id)
        entities = self._load_entity_rows(file_id, None, review_status="pending")
        relations = self._load_relation_rows(file_id, None, review_status="pending")
        attributes = self._load_pending_attributes(file_id)
        return {
            "entity_count": len(entities),
            "relation_count": len(relations),
            "attribute_count": len(attributes),
            "total": len(entities) + len(relations) + len(attributes),
        }

    def _load_pending_attributes(self, file_id: str) -> list[dict[str, Any]]:
        """加载指定文档待审核的属性数据（关联实体名）。"""
        from app.models.extraction import FileExtractionAttribute
        attrs = list(self.db.scalars(
            select(FileExtractionAttribute)
            .where(
                FileExtractionAttribute.file_id == file_id,
                FileExtractionAttribute.review_status == "pending",
            )
            .order_by(FileExtractionAttribute.id),
        ).all())
        return [{
            "entity_id": a.entity_id,
            "attr_name": a.attr_name,
            "attr_type": a.attr_type,
            "attr_value": a.attr_value,
            "source_chunk_id": a.source_chunk_id,
            "review_status": a.review_status,
        } for a in attrs]

    # ===================== 内部实现 =====================

    def _check_file(self, file_id: str) -> FileInfo:
        row = self.db.get(FileInfo, file_id)
        if row is None:
            raise NotFoundError(f"文件不存在: {file_id}")
        return row

    def _file_ids_by_knowledge(self, knowledge_id: int) -> list[str]:
        """按知识库取文件 ID 列表。"""
        return [row[0] for row in self.db.execute(
            select(FileInfo.file_id).where(FileInfo.knowledge_id == knowledge_id)
        ).all()]

    def _load_entity_rows(self, file_id: str | None, knowledge_id: int | None, review_status: str | None = None) -> list[dict[str, Any]]:
        conditions = []
        if file_id:
            self._check_file(file_id)
            conditions.append(FileExtractionEntity.file_id == file_id)
        elif knowledge_id is not None:
            file_ids = self._file_ids_by_knowledge(knowledge_id)
            if not file_ids:
                return []
            conditions.append(FileExtractionEntity.file_id.in_(file_ids))
        if review_status:
            conditions.append(FileExtractionEntity.review_status == review_status)
        stmt = select(FileExtractionEntity)
        if conditions:
            stmt = stmt.where(*conditions)
        entities = list(self.db.scalars(stmt.order_by(FileExtractionEntity.entity_id)).all())
        return [self._entity_to_dict(e) for e in entities]

    def _load_relation_rows(self, file_id: str | None, knowledge_id: int | None, review_status: str | None = None) -> list[dict[str, Any]]:
        if file_id:
            self._check_file(file_id)
            stmt = select(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id)
        elif knowledge_id is not None:
            file_ids = self._file_ids_by_knowledge(knowledge_id)
            if not file_ids:
                return []
            stmt = select(FileExtractionRelation).where(FileExtractionRelation.file_id.in_(file_ids))
        else:
            stmt = select(FileExtractionRelation)
        relations = list(self.db.scalars(stmt.order_by(FileExtractionRelation.relation_id)).all())
        return [self._relation_to_dict(r) for r in relations]

    def _entity_to_dict(self, e: FileExtractionEntity) -> dict[str, Any]:
        synonyms = e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms or [])
        return {
            "entity_id": e.entity_id,
            "entity_name": e.entity_name,
            "tag": e.tag,
            "synonyms": synonyms,
            "description": e.description,
            "fragment": e.fragment,
            "review_status": e.review_status,
        }

    def _relation_to_dict(self, r: FileExtractionRelation) -> dict[str, Any]:
        return {
            "relation_id": r.relation_id,
            "relation_from": r.relation_from,
            "relation_from_name": r.relation_from_name,
            "relation_type": r.relation_type or r.relation_name or "unknown",
            "relation_to": r.relation_to,
            "relation_to_name": r.relation_to_name,
            "source_chunk_id": r.source_chunk_id,
            "review_status": r.review_status,
        }

    def _slice_to_dict(self, s: FileSlice) -> dict[str, Any]:
        return {
            "slice_id": s.slice_id,
            "file_id": s.file_id,
            "chunk_index": s.chunk_index,
            "chunk_content": s.chunk_content,
            "page_number": s.page_number,
            "summary": s.summary,
            "keywords": s.keywords,
            "review_status": s.review_status,
        }


csv_service: CsvService = CsvService()

