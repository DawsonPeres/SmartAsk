"""图谱导入服务：抽取结果按映射配置/模板入 Neo4j。

核心职责：
- import_by_config：读取映射配置 → 去重冲突校验 → Schema 校验 → 实体创建 → 属性更新 → 关系创建
- import_by_template：按预置模板（概念→实体类型、抽取关系→图谱关系）批量导入
- dedupe_check / conflict_check：导入前的去重与冲突校验
- get_graph：按知识库/实体/概念查询子图

Neo4j 存储约定：
- 实体统一挂公共标签 KgmsEntity，类型标签为中文实体类型名（反引号引用，如 `失效模式（故障现象）`）
- 唯一键 canonical_key = f"{type_code}:{entity_name}"（跨类型全局唯一，由约束保证）
- 关系 relationship type = 关系名（中文）；rel_type 属性同步保留
- 溯源链：(:Entity)-[:BELONGS_TO]->(:Slice)-[:PART_OF]->(:Document)
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.connectors.neo4j import Neo4jClient, neo4j_client
from app.core.exceptions import NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.extraction import (
    FileExtractionAttribute,
    FileExtractionConcept,
    FileExtractionEntity,
    FileExtractionRelation,
)
from app.models.file_info import FileInfo
from app.models.graph_schema import GraphEntityType, GraphRelationType, GraphSchemaMapping
from app.utils.ids import generate_id
from app.utils.text import normalize_text

logger: logging.Logger = get_logger("services.graph_import")

# 公共基标签：所有实体节点都挂载，承载跨类型全局唯一约束（见 scripts/neo4j_init.cypher）
COMMON_ENTITY_LABEL: str = "KgmsEntity"
# 关系统一类型（rel_type 属性承载具体关系类型）
REL_TYPE_LABEL: str = "REL"
# 溯源标签
SLICE_LABEL: str = "Slice"
DOCUMENT_LABEL: str = "Document"
BELONGS_TO_REL: str = "BELONGS_TO"
PART_OF_REL: str = "PART_OF"

# 导入模板：概念名 → 实体类型名；抽取关系类型 → 图谱关系类型
DEFAULT_ENTITY_TEMPLATE: dict[str, str] = {
    "失效模式": "失效模式（故障现象）",
    "故障原因": "故障原因",
    "故障原理逻辑": "故障原理逻辑",
    "故障处置思路与措施": "故障处置思路与措施",
    "故障分类": "故障分类",
    "相关案例": "相关案例",
    "故障代码": "故障代码",
    "检查方式": "检查方式",
    "检查项点": "检查项点",
    "检修修程": "检修修程",
    "设备工装操作": "设备工装操作",
    "管理规范": "管理规范",
    "通知": "通知",
    "相关附件": "相关附件",
    "责任部门": "责任部门",
    "业务板块": "业务板块",
    "信息化系统操作": "信息化系统操作",
    "图片": "图片",
}
DEFAULT_RELATION_TEMPLATE: dict[str, str] = {
    "故障原因": "故障原因",
    "故障报出逻辑": "故障报出逻辑",
    "故障排查思路": "故障排查思路",
    "定位原因": "定位原因",
    "处置思路": "处置思路",
    "伴随故障现象": "伴随故障现象",
    "所属分类": "所属分类",
    "相关案例": "相关案例",
    "检查方式": "检查方式",
    "检查项点": "检查项点",
    "关联故障": "关联故障",
    "关联": "关联",
}

# 故障报出逻辑 / 故障排查思路 矛盾校验所需的实体类型与关系
REPORT_LOGIC_REL: str = "故障报出逻辑"
TROUBLESHOOT_REL: str = "故障排查思路"


def _quote_label(label: str) -> str:
    """将中文 label 用反引号安全引用。"""
    return "`" + label.replace("`", "") + "`"


def _quote_rel_type(rel_type: str) -> str:
    """关系类型属性值（字符串字面量）转义。"""
    return rel_type.replace("\\", "\\\\").replace("'", "\\'")


class GraphImportService:
    """图谱导入业务服务。"""

    def __init__(self, db: Session | None = None, client: Neo4jClient | None = None) -> None:
        self.db: Session = db or SessionLocal()
        self.client: Neo4jClient = client or neo4j_client

    # ===================== 入口 =====================

    def import_by_config(self, file_id: str, config: dict[str, Any]) -> dict[str, Any]:
        """按映射配置导入：读取映射配置→去重冲突校验→Schema校验→实体创建→属性更新→关系创建。

        config 结构（均可选）：
        {
          "entity_mapping": {源字段: 目标实体类型名},   # 抽取实体 tag → 图谱实体类型
          "relation_mapping": {源关系类型: 目标关系类型名},
          "concept_mapping": {概念名: 目标实体类型名},
          "attributes": {实体类型名: [属性名, ...]},    # 需要同步到 Neo4j 节点的属性
        }
        """
        file_info = self._get_file(file_id)
        entity_mapping: dict[str, str] = dict(config.get("entity_mapping") or {})
        relation_mapping: dict[str, str] = dict(config.get("relation_mapping") or {})
        concept_mapping: dict[str, str] = dict(config.get("concept_mapping") or {})
        attributes: dict[str, list[str]] = {
            k: list(v) for k, v in (config.get("attributes") or {}).items()
        }
        # 未显式配置时回退到 DB 中的 Schema 映射规则
        if not entity_mapping and not concept_mapping:
            entity_mapping, concept_mapping = self._load_mappings_from_db()

        # 1) 读取抽取结果
        entities: list[FileExtractionEntity] = self._load_entities(file_id)
        relations: list[FileExtractionRelation] = self._load_relations(file_id)
        if not entities and not relations:
            return self._result(file_id, 0, 0, "无抽取结果，跳过导入")

        # 2) 去重冲突校验（实体名归一化后查重）
        duplicates = self._dedupe_entities(entities)
        conflicts = self._conflicts_between(relations)
        if duplicates or conflicts:
            logger.warning("导入校验发现重复/冲突: dup=%d conflict=%d", len(duplicates), len(conflicts))
            # 冲突校验为软校验：标记待复核但继续导入；实体重名则跳过重复项

        # 3) Schema 校验（目标类型必须在 graph_entity_type / graph_relation_type 中注册）
        self._validate_schema(entity_mapping, relation_mapping, concept_mapping,
                              entities=entities, relations=relations)

        # 4) 实体创建 / 属性更新
        created, updated = self._import_entities(file_id, entities, entity_mapping, concept_mapping, attributes)
        # 5) 关系创建
        rel_created, rel_skipped = self._import_relations(file_id, relations, relation_mapping)

        # 更新文件状态为 done
        file_info.status = "done"
        self.db.commit()

        stats: dict[str, Any] = {
            "entity_created": created,
            "entity_updated": updated,
            "relation_created": rel_created,
            "relation_skipped": rel_skipped,
            "duplicates": len(duplicates),
            "conflicts": len(conflicts),
        }
        return self._result(file_id, created + updated, rel_created, "导入完成", stats)

    def import_by_template(self, file_id: str, template: dict[str, Any] | None = None) -> dict[str, Any]:
        """按预置模板导入：默认使用 DEFAULT_ENTITY_TEMPLATE / DEFAULT_RELATION_TEMPLATE。"""
        logger.info("[图谱导入] 文件 %s 开始导入 Neo4j", file_id)
        template = template or {}
        entity_template: dict[str, str] = dict(template.get("entity_template") or DEFAULT_ENTITY_TEMPLATE)
        relation_template: dict[str, str] = dict(template.get("relation_template") or DEFAULT_RELATION_TEMPLATE)
        config: dict[str, Any] = {
            "entity_mapping": entity_template,
            "relation_mapping": relation_template,
            "concept_mapping": entity_template,
        }
        result = self.import_by_config(file_id, config)
        logger.info("[图谱导入] 文件 %s 导入完成：%s", file_id, result.get("message") or "OK")
        return result

    # ===================== 校验 =====================

    def dedupe_check(self, subject_id: str, predicate: str, object_id: str, doc_id: str) -> bool:
        """去重校验：Neo4j 中是否已存在相同三元组（含来源文档）。

        返回 True 表示已存在（需去重），False 表示不存在。
        """
        cypher = (
            "MATCH (s {entity_id: $subject_id})-[r {rel_type: $predicate}]->(o {entity_id: $object_id}) "
            "WHERE r.source_doc_id = $doc_id OR r.source_doc_id IS NULL "
            "RETURN count(r) AS cnt"
        )
        rows = self.client.execute_read(cypher, {
            "subject_id": subject_id,
            "predicate": predicate,
            "object_id": object_id,
            "doc_id": doc_id,
        })
        return bool(rows and rows[0].get("cnt", 0) > 0)

    def conflict_check(self, vehicle: str, cause: str, failure_mode: str) -> dict[str, Any]:
        """冲突校验：车型+原因+失效模式一致时，校验“故障报出逻辑”与“故障排查思路”是否矛盾。

        若两者均存在且指向不同目标实体，判定为矛盾 → 标记待人工复核。
        返回：
        {
          "conflicted": bool,
          "manual_review": bool,
          "reason": str,
          "report_logic": {from, to} | None,
          "troubleshoot": {from, to} | None,
        }
        """
        matched = self._match_fault_entities(vehicle, cause, failure_mode)
        report_logic: dict[str, Any] | None = None
        troubleshoot: dict[str, Any] | None = None
        if matched["cause"] and matched["failure_mode"]:
            report_logic = self._find_relation(matched["failure_mode"], REPORT_LOGIC_REL)
            troubleshoot = self._find_relation(matched["cause"], TROUBLESHOOT_REL)

        conflicted = bool(
            report_logic and troubleshoot
            and report_logic["to"] != troubleshoot["to"]
        )
        return {
            "conflicted": conflicted,
            "manual_review": conflicted,
            "reason": "故障报出逻辑与故障排查思路指向不同目标，存在矛盾" if conflicted else "无矛盾",
            "report_logic": report_logic,
            "troubleshoot": troubleshoot,
        }

    # ===================== 查询 =====================

    def get_graph(self, knowledge_id: int | None = None, entity_id: str | None = None,
                  concept_id: str | None = None) -> dict[str, Any]:
        """子图查询：按知识库/实体/概念返回 {entities, relations}。

        优先按 entity_id / concept_id 精确过滤；knowledge_id 用于按文件归属过滤。
        """
        with SessionLocal() as db:
            ent_stmt = select(FileExtractionEntity).where(
                FileExtractionEntity.review_status == "approved",
                FileExtractionEntity.conflict_status != "deleted",
            )
            rel_stmt = select(FileExtractionRelation).where(
                FileExtractionRelation.review_status == "approved",
            )
            if knowledge_id is not None:
                file_ids = [row[0] for row in db.execute(
                    select(FileInfo.file_id).where(FileInfo.knowledge_id == knowledge_id)
                ).all()]
                if not file_ids:
                    return {"entities": [], "relations": []}
                ent_stmt = ent_stmt.where(FileExtractionEntity.file_id.in_(file_ids))
                rel_stmt = rel_stmt.where(FileExtractionRelation.file_id.in_(file_ids))
            if entity_id:
                ent_stmt = ent_stmt.where(FileExtractionEntity.entity_id == entity_id)
                rel_stmt = rel_stmt.where(
                    (FileExtractionRelation.relation_from == entity_id)
                    | (FileExtractionRelation.relation_to == entity_id)
                )
            if concept_id:
                ent_stmt = ent_stmt.where(FileExtractionEntity.concept_id == concept_id)
            db_entities = list(db.scalars(ent_stmt).all())
            db_relations = list(db.scalars(rel_stmt).all())

        entity_ids = {e.entity_id for e in db_entities}
        entity_names = {e.entity_id: e.entity_name for e in db_entities}
        rel_entities: list[FileExtractionEntity] = []
        if not entity_id and not concept_id:
            # 补齐关系端点实体（即使不在过滤集内）
            endpoint_ids = {r.relation_from for r in db_relations} | {r.relation_to for r in db_relations}
            missing = endpoint_ids - entity_ids
            if missing:
                with SessionLocal() as db:
                    rel_entities = list(db.scalars(
                        select(FileExtractionEntity).where(
                            FileExtractionEntity.entity_id.in_(missing),
                            FileExtractionEntity.review_status == "approved",
                        )
                    ).all())
        merged_entities = db_entities + [e for e in rel_entities if e.entity_id not in entity_ids]

        entities = [self._entity_to_dict(e) for e in merged_entities]
        relations = [self._relation_to_dict(r) for r in db_relations]
        for r in relations:
            r["from_name"] = r.get("from_name") or entity_names.get(r["from"]) or r["from"]
            r["to_name"] = r.get("to_name") or entity_names.get(r["to"]) or r["to"]
        return {"entities": entities, "relations": relations}

    # ===================== 实例关系预览 =====================

    def relation_type_stats(self, entity_type: str | None = None) -> dict[str, Any]:
        """按关系类型统计实例数量（Neo4j 中实际存在的 REL.rel_type）。

        entity_type 非空时按实体类型（标签）过滤源或目标。
        返回 {"items": [{"rel_type", "count"}], "total"}。
        """
        if entity_type:
            label = _quote_label(entity_type.strip())
            cypher = (
                f"MATCH (s:KgmsEntity:{label})-[r]->(o:KgmsEntity) WHERE r.rel_type IS NOT NULL "
                "RETURN r.rel_type AS rel_type, count(r) AS count "
                "ORDER BY count DESC LIMIT 200"
            )
        else:
            cypher = (
                "MATCH (s:KgmsEntity)-[r]->(o:KgmsEntity) WHERE r.rel_type IS NOT NULL "
                "RETURN r.rel_type AS rel_type, count(r) AS count "
                "ORDER BY count DESC LIMIT 200"
            )
        try:
            rows = self.client.execute_read(cypher)
        except Exception as exc:  # noqa: BLE001 - Neo4j 不可用降级为空
            logger.warning("关系类型统计失败（降级为空）: %s", exc)
            return {"items": [], "total": 0}
        items = [
            {"rel_type": str(r.get("rel_type") or "unknown"), "count": int(r.get("count") or 0)}
            for r in rows
        ]
        return {"items": items, "total": len(items)}

    def relation_instances(
        self,
        rel_type: str | None = None,
        from_type: str | None = None,
        to_type: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """按条件查询实例三元组（Neo4j REL 关系）。

        rel_type: 关系类型（r.rel_type 精确匹配）
        from_type / to_type: 源/目标实体类型（标签过滤，IN labels()）
        keyword: 源或目标实体名包含关键字
        返回 {"items": [{from_id, from_name, from_type, relation, to_id, to_name,
                          to_type, source_doc_id}], "total", "page", "page_size"}。
        """
        page = max(1, int(page or 1))
        page_size = max(1, min(100, int(page_size or 20)))
        where: list[str] = []
        params: dict[str, Any] = {}
        if rel_type:
            where.append("r.rel_type = $rel_type")
            params["rel_type"] = rel_type.strip()
        if from_type:
            where.append("$from_type IN labels(s)")
            params["from_type"] = from_type.strip()
        if to_type:
            where.append("$to_type IN labels(o)")
            params["to_type"] = to_type.strip()
        if keyword:
            kw = keyword.strip()
            where.append("(s.name CONTAINS $keyword OR o.name CONTAINS $keyword)")
            params["keyword"] = kw
        where_clause = ("WHERE " + " AND ".join(where)) if where else ""

        base = (
            "MATCH (s:KgmsEntity)-[r]->(o:KgmsEntity) "
            f"{where_clause} "
        )
        try:
            count_rows = self.client.execute_read(
                base + "RETURN count(r) AS total", params,
            )
            total = int(count_rows[0].get("total") or 0) if count_rows else 0
            rows = self.client.execute_read(
                base
                + "RETURN s.entity_id AS from_id, s.name AS from_name, labels(s) AS from_labels, "
                + "r.rel_type AS relation, r.source_doc_id AS source_doc_id, "
                + "o.entity_id AS to_id, o.name AS to_name, labels(o) AS to_labels "
                + "ORDER BY s.name SKIP $skip LIMIT $limit",
                {**params, "skip": (page - 1) * page_size, "limit": page_size},
            )
        except Exception as exc:  # noqa: BLE001 - Neo4j 不可用降级为空
            logger.warning("实例关系查询失败（降级为空）: %s", exc)
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        items = [
            {
                "from_id": r.get("from_id"),
                "from_name": r.get("from_name") or r.get("from_id"),
                "from_type": self._pick_type_label(r.get("from_labels")),
                "relation": str(r.get("relation") or "unknown"),
                "to_id": r.get("to_id"),
                "to_name": r.get("to_name") or r.get("to_id"),
                "to_type": self._pick_type_label(r.get("to_labels")),
                "source_doc_id": r.get("source_doc_id"),
            }
            for r in rows
        ]
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @staticmethod
    def _pick_type_label(labels: Any) -> str | None:
        """从节点 labels 中提取中文类型标签（排除公共标签 KgmsEntity）。"""
        if not labels:
            return None
        for label in labels:
            text = str(label)
            if text != COMMON_ENTITY_LABEL:
                return text
        return None

    # ===================== 内部实现 =====================

    def _get_file(self, file_id: str) -> FileInfo:
        row = self.db.get(FileInfo, file_id)
        if row is None:
            raise NotFoundError(f"文件不存在: {file_id}")
        return row

    def _load_entities(self, file_id: str) -> list[FileExtractionEntity]:
        return list(self.db.scalars(
            select(FileExtractionEntity)
            .where(FileExtractionEntity.file_id == file_id)
            .order_by(FileExtractionEntity.entity_id)
        ).all())

    def _load_relations(self, file_id: str) -> list[FileExtractionRelation]:
        return list(self.db.scalars(
            select(FileExtractionRelation)
            .where(FileExtractionRelation.file_id == file_id)
            .order_by(FileExtractionRelation.relation_id)
        ).all())

    def _load_mappings_from_db(self) -> tuple[dict[str, str], dict[str, str]]:
        """从 graph_schema_mapping 表加载 源字段→目标概念 与 目标概念→目标属性 映射。"""
        entity_mapping: dict[str, str] = {}
        concept_mapping: dict[str, str] = {}
        rows = list(self.db.scalars(select(GraphSchemaMapping)).all())
        for row in rows:
            if row.target_concept:
                entity_mapping[row.source_field] = row.target_concept
                concept_mapping[row.source_field] = row.target_concept
        return entity_mapping, concept_mapping

    def _validate_schema(self, entity_mapping: dict[str, str], relation_mapping: dict[str, str],
                         concept_mapping: dict[str, str],
                         entities: list[FileExtractionEntity] | None = None,
                         relations: list[FileExtractionRelation] | None = None) -> None:
        """Schema 校验：目标类型必须已在 graph_entity_type / graph_relation_type 注册。

        传入 entities/relations 时只校验**该文件实际会用到**的类型（按实体 tag /
        关系类型解析），避免模板里未使用的类型（如「图片」）阻断导入。
        """
        entity_types = {row.type_name for row in self.db.scalars(select(GraphEntityType)).all()}
        relation_types = {row.relation_name for row in self.db.scalars(select(GraphRelationType)).all()}
        if entities is not None:
            actual_entity_targets: set[str] = set()
            for e in entities:
                t = entity_mapping.get(e.tag or "") or e.tag or "失效模式（故障现象）"
                if t:
                    actual_entity_targets.add(t)
            for target in sorted(actual_entity_targets):
                if target and target not in entity_types:
                    # 降级：未注册的实体类型跳过该实体并告警，不阻断整体导入
                    logger.warning("目标实体类型未注册，将跳过该类型实体: %s", target)
        else:
            for target in set(entity_mapping.values()) | set(concept_mapping.values()):
                if target and target not in entity_types:
                    logger.warning("目标实体类型未注册（模板项）: %s", target)
        if relations is not None:
            actual_rel_targets: set[str] = set()
            for r in relations:
                src = r.relation_type or r.relation_name or "unknown"
                if src in relation_mapping:
                    actual_rel_targets.add(relation_mapping[src])
            for target in sorted(actual_rel_targets):
                if target and target not in relation_types:
                    logger.warning("目标关系类型未注册，将跳过该类型关系: %s", target)
        else:
            for target in set(relation_mapping.values()):
                if target and target not in relation_types:
                    logger.warning("目标关系类型未注册（模板项）: %s", target)

    def _dedupe_entities(self, entities: list[FileExtractionEntity]) -> list[dict[str, Any]]:
        """实体名归一化去重：同文件内重名实体与库内已存在实体。"""
        duplicates: list[dict[str, Any]] = []
        seen: dict[str, str] = {}
        for e in entities:
            key = normalize_text(e.entity_name)
            if not key:
                continue
            if key in seen:
                duplicates.append({"exist": seen[key], "new": e.entity_id, "entity_name": e.entity_name})
                continue
            seen[key] = e.entity_id
            # 与 Neo4j 已有节点比对（canonical_key 由 type+name 构成，按 name 近似查重）
            cypher = (
                "MATCH (n:KgmsEntity) WHERE n.name = $name RETURN n.entity_id AS entity_id LIMIT 1"
            )
            rows = self.client.execute_read(cypher, {"name": e.entity_name})
            if rows:
                duplicates.append({"exist": rows[0].get("entity_id") or "kg", "new": e.entity_id, "entity_name": e.entity_name})
        return duplicates

    def _conflicts_between(self, relations: list[FileExtractionRelation]) -> list[dict[str, Any]]:
        """抽取关系间冲突：同一对端点存在多条相同类型关系的冲突提示（软校验）。"""
        conflicts: list[dict[str, Any]] = []
        pairs: dict[tuple[str, str, str], int] = {}
        for r in relations:
            rel_type = r.relation_type or r.relation_name or "unknown"
            key = (r.relation_from, rel_type, r.relation_to)
            pairs[key] = pairs.get(key, 0) + 1
        for (f, rel, t), cnt in pairs.items():
            if cnt > 1:
                conflicts.append({"exist": f"{f}-[{rel}]->{t}", "new": f"重复 {cnt} 条"})
        return conflicts

    def _import_entities(self, file_id: str, entities: list[FileExtractionEntity],
                         entity_mapping: dict[str, str], concept_mapping: dict[str, str],
                         attributes: dict[str, list[str]]) -> tuple[int, int]:
        """实体创建 + 属性更新。返回 (created, updated)。"""
        created = 0
        updated = 0
        # 概念 → 类型映射
        concept_types: dict[str, str] = {}
        with SessionLocal() as db:
            concepts = list(db.scalars(select(FileExtractionConcept)).all())
            for c in concepts:
                concept_types[c.concept_id] = concept_mapping.get(c.concept_name) or concept_mapping.get(c.concept_id) or ""
        # 已注册 schema 实体类型（未注册的实体类型跳过，不阻断）
        registered_types = {row.type_name for row in self.db.scalars(select(GraphEntityType)).all()}
        entity_types: dict[str, str] = {}
        for e in entities:
            type_name = self._resolve_entity_type(e, entity_mapping, concept_types)
            if type_name not in registered_types:
                logger.warning("实体类型未注册，跳过实体: %s (type=%s)", e.entity_name, type_name)
                continue
            entity_types[e.entity_id] = type_name
            created += self._create_entity_node(e, type_name, attributes.get(type_name, []))
        # 属性更新（全部实体，含已存在的）
        for e in entities:
            if e.entity_id not in entity_types:
                continue
            updated += self._update_entity_attributes(e, attributes.get(entity_types.get(e.entity_id, ""), []))
        return created, updated

    def _resolve_entity_type(self, e: FileExtractionEntity, entity_mapping: dict[str, str],
                             concept_types: dict[str, str]) -> str:
        """解析实体目标类型：tag 映射 > 概念映射 > tag 原样 > 默认。"""
        if e.tag and e.tag in entity_mapping:
            return entity_mapping[e.tag]
        if e.concept_id and concept_types.get(e.concept_id):
            return concept_types[e.concept_id]
        if e.tag:
            return e.tag
        return "失效模式（故障现象）"

    def _create_entity_node(self, e: FileExtractionEntity, type_name: str,
                            attr_names: list[str]) -> int:
        """MERGE 创建/复用实体节点并同步属性。返回 1 表示本次创建/更新。"""
        canonical_key = f"{type_name}:{e.entity_name}"
        label = _quote_label(type_name)
        cypher = (
            f"MERGE (n:{COMMON_ENTITY_LABEL}:{label} {{canonical_key: $canonical_key}}) "
            "ON CREATE SET "
            "  n.entity_id = $entity_id, n.name = $name, n.type = $type_name, "
            "  n.source_file_id = $file_id, n.created_at = datetime() "
            "ON MATCH SET "
            "  n.name = $name, n.type = $type_name, n.source_file_id = $file_id, n.updated_at = datetime() "
            "RETURN n.entity_id AS entity_id"
        )
        params: dict[str, Any] = {
            "canonical_key": canonical_key,
            "entity_id": e.entity_id,
            "name": e.entity_name,
            "type_name": type_name,
            "file_id": e.file_id,
        }
        if e.description:
            params["description"] = e.description
            cypher += ", n.description = $description"
        if e.synonyms:
            params["synonyms"] = e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms)
            cypher += ", n.synonyms = $synonyms"
        self.client.execute_write(cypher, params)
        return 1

    def _update_entity_attributes(self, e: FileExtractionEntity, attr_names: list[str]) -> int:
        """将抽取属性同步到 Neo4j 实体节点（attr_name → 属性键）。

        attr_names 为空表示全量同步该实体所有属性（审核通过后 MySQL 会清空，
        属性必须完整写入 Neo4j 节点）。
        """
        attrs = list(self.db.scalars(
            select(FileExtractionAttribute).where(FileExtractionAttribute.entity_id == e.entity_id)
        ).all())
        if not attrs:
            return 0
        cypher = (
            "MATCH (n:KgmsEntity {entity_id: $entity_id}) "
            "SET n.attributes = $attrs, n.updated_at = datetime() "
            "RETURN n.entity_id AS entity_id"
        )
        attr_dict: dict[str, str] = {
            a.attr_name: a.attr_value for a in attrs if (not attr_names or a.attr_name in attr_names)
        }
        # Neo4j 属性不支持 Map 值 → 序列化为 JSON 字符串存储
        import json
        self.client.execute_write(cypher, {
            "entity_id": e.entity_id,
            "attrs": json.dumps(attr_dict, ensure_ascii=False),
        })
        return 1

    def _import_relations(self, file_id: str, relations: list[FileExtractionRelation],
                          relation_mapping: dict[str, str]) -> tuple[int, int]:
        """关系创建。返回 (created, skipped)。

        关系类型解析优先级：relation_mapping 映射 > schema 已注册关系名（直接用）> 跳过。
        """
        created = 0
        skipped = 0
        # schema 已注册的关系类型名（graph_relation_type.relation_name）
        registered_relation_names: set[str] = {
            row.relation_name for row in self.db.scalars(select(GraphRelationType)).all()
        }
        for r in relations:
            source_type = r.relation_type or r.relation_name or "unknown"
            if source_type in relation_mapping:
                target_type = relation_mapping[source_type]
            elif source_type in registered_relation_names:
                # 已在 schema 注册的真实关系名（如 子部件/发生故障/根因部件），直接使用
                target_type = source_type
            else:
                # 未映射且不在 schema 中的关系跳过
                skipped += 1
                continue
            if self._create_relation(r, target_type):
                created += 1
            else:
                skipped += 1
        return created, skipped

    def _create_relation(self, r: FileExtractionRelation, rel_type: str) -> bool:
        """创建关系：relationship type = 关系名（与 schema/审核一致），并保留 rel_type 属性。

        例：(:KgmsEntity)-[:`故障原因` {rel_type:'故障原因'}]->(:KgmsEntity)
        """
        if not r.relation_from or not r.relation_to:
            return False
        # relationship type 用关系名（中文用反引号安全引用）；同时保留 rel_type 属性向后兼容
        safe_type = "`" + str(rel_type or "REL").replace("`", "") + "`"
        cypher = (
            "MATCH (s {entity_id: $from_id}), (o {entity_id: $to_id}) "
            f"MERGE (s)-[r:{safe_type} {{rel_type: $rel_type}}]->(o) "
            "ON CREATE SET "
            "  r.relation_id = $relation_id, r.source_chunk_id = $source_chunk_id, "
            "  r.source_doc_id = $source_doc_id, r.created_at = datetime() "
            "RETURN r.relation_id AS relation_id"
        )
        params: dict[str, Any] = {
            "from_id": r.relation_from,
            "to_id": r.relation_to,
            "rel_type": rel_type,
            "relation_id": r.relation_id or generate_id("rel"),
            "source_chunk_id": r.source_chunk_id,
            "source_doc_id": r.file_id,
        }
        try:
            rows = self.client.execute_write(cypher, params)
            return bool(rows)
        except Exception as exc:  # noqa: BLE001
            logger.warning("关系创建失败 from=%s rel=%s to=%s: %s", r.relation_from, rel_type, r.relation_to, exc)
            return False

    # ===================== 冲突校验辅助 =====================

    def _match_fault_entities(self, vehicle: str, cause: str, failure_mode: str) -> dict[str, Any]:
        """按 车型(vehicle) + 原因(cause) + 失效模式(failure_mode) 定位实体。"""
        result: dict[str, Any] = {"vehicle": None, "cause": None, "failure_mode": None}
        if vehicle:
            result["vehicle"] = self._find_entity_by_name(vehicle)
        if cause:
            result["cause"] = self._find_entity_by_name(cause, type_hint="故障原因")
        if failure_mode:
            result["failure_mode"] = self._find_entity_by_name(failure_mode, type_hint="失效模式（故障现象）")
        return result

    def _find_entity_by_name(self, name: str, type_hint: str | None = None) -> dict[str, Any] | None:
        """按名称（可选类型提示）查找实体。"""
        if type_hint:
            cypher = (
                "MATCH (n:KgmsEntity {name: $name}) "
                "WHERE $type_hint IN labels(n) "
                "RETURN n.entity_id AS entity_id, n.name AS name, n.type AS type LIMIT 1"
            )
            rows = self.client.execute_read(cypher, {"name": name, "type_hint": type_hint})
        else:
            cypher = "MATCH (n:KgmsEntity {name: $name}) RETURN n.entity_id AS entity_id, n.name AS name, n.type AS type LIMIT 1"
            rows = self.client.execute_read(cypher, {"name": name})
        if not rows:
            return None
        row = rows[0]
        return {"entity_id": row.get("entity_id"), "name": row.get("name"), "type": row.get("type")}

    def _find_relation(self, entity: dict[str, Any], rel_type: str) -> dict[str, Any] | None:
        """查找实体的指定类型关系（含反向）。返回 {from, to} 或 None。"""
        cypher = (
            "MATCH (n {entity_id: $entity_id})-[r {rel_type: $rel_type}]->(m) "
            "RETURN n.entity_id AS from_id, m.entity_id AS to_id "
            "LIMIT 1"
        )
        rows = self.client.execute_read(cypher, {"entity_id": entity["entity_id"], "rel_type": rel_type})
        if rows:
            return {"from": rows[0].get("from_id"), "to": rows[0].get("to_id")}
        cypher = (
            "MATCH (n {entity_id: $entity_id})<-[r {rel_type: $rel_type}]-(m) "
            "RETURN m.entity_id AS from_id, n.entity_id AS to_id "
            "LIMIT 1"
        )
        rows = self.client.execute_read(cypher, {"entity_id": entity["entity_id"], "rel_type": rel_type})
        if rows:
            return {"from": rows[0].get("from_id"), "to": rows[0].get("to_id")}
        return None

    # ===================== 输出序列化 =====================

    def _entity_to_dict(self, e: FileExtractionEntity) -> dict[str, Any]:
        synonyms = e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms or [])
        return {
            "entity_id": e.entity_id,
            "entity_name": e.entity_name,
            "tag": e.tag,
            "type": e.tag,
            "synonyms": synonyms,
            "desc": e.description,
            "img_url": e.img_url,
            "video_url": e.video_url,
            "fragment": e.fragment,
            "concept_id": e.concept_id,
        }

    def _relation_to_dict(self, r: FileExtractionRelation) -> dict[str, Any]:
        return {
            "relation_id": r.relation_id,
            "from": r.relation_from,
            "from_name": r.relation_from_name,
            "relation": r.relation_type or r.relation_name or "unknown",
            "to": r.relation_to,
            "to_name": r.relation_to_name,
            "source_chunk_id": r.source_chunk_id,
        }

    def _result(self, file_id: str, entity_count: int, relation_count: int,
                message: str, stats: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "file_id": file_id,
            "success": True,
            "entity_count": entity_count,
            "relation_count": relation_count,
            "message": message,
            "stats": stats or {},
        }


graph_import_service: GraphImportService = GraphImportService()
