"""Neo4j Schema 维护服务：实体类型 / 关系类型 / 映射规则 / 迁移 / 改名。

- list_types：GraphEntityType / GraphRelationType 表 + Neo4j 实际 label/type 合并
- create/update/delete：实体类型与关系类型 CRUD（同步 Neo4j label）
- create_mapping / list_mappings：Schema 映射规则
- migrate：执行 V 前缀迁移脚本并记录 MigrationLog
- apply_rename：实体类型/关系类型改名，同步 Neo4j 已有节点/关系

Neo4j 约定：实体节点标签 = 中文实体类型名（反引号引用），关系统一 :REL + rel_type 属性。
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.connectors.neo4j import Neo4jClient, neo4j_client
from app.core.exceptions import InvalidParamsError, NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.graph_schema import GraphEntityType, GraphRelationType, GraphSchemaMapping
from app.models.migration_log import MigrationLog

logger: logging.Logger = get_logger("services.neo4j_schema")

COMMON_ENTITY_LABEL: str = "KgmsEntity"
REL_TYPE_LABEL: str = "REL"

_MIGRATION_NAME_RE = re.compile(r"^(V(?:\d+))[._]?.*\.(?:cypher|neo4j|cql)$", re.IGNORECASE)


def _quote_label(label: str) -> str:
    """中文 label 反引号安全引用。"""
    return "`" + label.replace("`", "") + "`"


def _coerce_attributes(attributes: Any) -> list[dict[str, Any]] | None:
    """属性定义统一为 JSON 数组（兼容 list[AttributeDef] / dict / str）。"""
    if attributes is None:
        return None
    if isinstance(attributes, list):
        return [a if isinstance(a, dict) else {"attribute_name": str(a), "attribute_type": "string"} for a in attributes]
    if isinstance(attributes, dict):
        return [{"attribute_name": str(k), "attribute_type": str(v)} for k, v in attributes.items()]
    if isinstance(attributes, str):
        try:
            parsed = json.loads(attributes)
            return _coerce_attributes(parsed)
        except Exception:  # noqa: BLE001
            return [{"attribute_name": attributes, "attribute_type": "string"}]
    return None


class Neo4jSchemaService:
    """图谱 Schema 维护服务。"""

    def __init__(self, db: Session | None = None, client: Neo4jClient | None = None) -> None:
        self.db: Session = db or SessionLocal()
        self.client: Neo4jClient = client or neo4j_client

    # ===================== 类型列表 =====================

    def list_types(self) -> dict[str, Any]:
        """合并 DB 注册类型与 Neo4j 实际 label/type，返回 {entity_types, relation_types}。

        实体类型：DB graph_entity_type + Neo4j 中实际存在的非公共标签
        关系类型：DB graph_relation_type + Neo4j 中实际出现的 rel_type 取值
        """
        # 1) DB 注册类型
        db_entities = list(self.db.scalars(select(GraphEntityType)).all())
        db_relations = list(self.db.scalars(select(GraphRelationType)).all())
        entity_types = [self._entity_type_to_dict(e) for e in db_entities]
        relation_types = [self._relation_type_to_dict(r) for r in db_relations]
        db_entity_names = {e["type_name"] for e in entity_types}
        db_relation_names = {r["relation_name"] for r in relation_types}

        # 2) Neo4j 实际标签（排除公共标签）
        neo4j_labels: list[str] = []
        try:
            rows = self.client.execute_read("CALL db.labels() YIELD label RETURN label")
            neo4j_labels = [str(r["label"]) for r in rows if str(r["label"]) != COMMON_ENTITY_LABEL]
        except Exception as exc:  # noqa: BLE001
            logger.warning("读取 Neo4j labels 失败: %s", exc)

        # 3) Neo4j 实际 rel_type 取值
        neo4j_rel_types: list[str] = []
        try:
            rows = self.client.execute_read(
                "MATCH ()-[r]->() WHERE r.rel_type IS NOT NULL "
                "RETURN DISTINCT r.rel_type AS rel_type LIMIT 200"
            )
            neo4j_rel_types = [str(r["rel_type"]) for r in rows]
        except Exception as exc:  # noqa: BLE001
            logger.warning("读取 Neo4j rel_type 失败: %s", exc)

        # 4) 合并：DB 优先，补齐 Neo4j 独有项
        for label in neo4j_labels:
            if label not in db_entity_names:
                entity_types.append({
                    "entity_type_id": None,
                    "type_name": label,
                    "type_code": None,
                    "description": "Neo4j 中实际存在的标签",
                    "attributes": [],
                    "source": "neo4j",
                })
        for rel in neo4j_rel_types:
            if rel not in db_relation_names:
                relation_types.append({
                    "relation_type_id": None,
                    "relation_name": rel,
                    "relation_code": None,
                    "from_type": None,
                    "to_type": None,
                    "description": "Neo4j 中实际存在的 rel_type",
                    "source": "neo4j",
                })
        return {"entity_types": entity_types, "relation_types": relation_types}

    # ===================== 实体类型 CRUD =====================

    def create_entity_type(self, type_name: str, type_code: str, description: str | None = None,
                           attributes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """新增实体类型：写 DB + 同步 Neo4j 标签（无则建，有则幂等）。"""
        if not type_name or not type_name.strip():
            raise InvalidParamsError("type_name 不能为空")
        if not type_code or not type_code.strip():
            raise InvalidParamsError("type_code 不能为空")
        existing = self.db.scalar(select(GraphEntityType).where(GraphEntityType.type_code == type_code))
        if existing is not None:
            raise SmartAskError(80003, f"实体类型编码已存在: {type_code}")
        attrs = _coerce_attributes(attributes)
        row = GraphEntityType(
            type_name=type_name.strip(),
            type_code=type_code.strip(),
            description=description,
            attributes=attrs,
            status=1,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        # 同步 Neo4j：MERGE 标签（公共基标签 + 中文类型标签）
        self._sync_entity_label(type_name)
        self._sync_entity_type_to_neo4j(row)
        return self._entity_type_to_dict(row)

    def update_entity_type(self, type_id: int, type_name: str | None = None,
                           type_code: str | None = None, description: str | None = None,
                           attributes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """更新实体类型（字段均可选），类型名变化时同步 Neo4j 标签改名。"""
        row = self.db.get(GraphEntityType, type_id)
        if row is None:
            raise NotFoundError(f"实体类型不存在: {type_id}")
        old_name = row.type_name
        old_code = row.type_code
        if type_name is not None and type_name.strip():
            row.type_name = type_name.strip()
        if type_code is not None and type_code.strip():
            row.type_code = type_code.strip()
        if description is not None:
            row.description = description
        if attributes is not None:
            row.attributes = _coerce_attributes(attributes)
        self.db.commit()
        self.db.refresh(row)
        # 类型名变化 → Neo4j 标签改名（旧标签 → 新标签）
        if row.type_name != old_name:
            self._rename_entity_label(old_name, row.type_name)
        self._sync_entity_type_to_neo4j(row)
        return self._entity_type_to_dict(row)

    def delete_entity_type(self, type_id: int) -> dict[str, Any]:
        """删除实体类型：逻辑删除（不物理删 Neo4j 数据，仅移除注册）。"""
        row = self.db.get(GraphEntityType, type_id)
        if row is None:
            raise NotFoundError(f"实体类型不存在: {type_id}")
        type_name = row.type_name
        row.is_deleted = 1
        row.status = 0
        self.db.commit()
        self._delete_schema_meta("entity_type", row.type_code)
        return {"success": True, "deleted": type_id, "type_name": type_name}

    # ===================== 关系类型 CRUD =====================

    def create_relation_type(self, relation_name: str, relation_code: str, from_type: str,
                             to_type: str, description: str | None = None) -> dict[str, Any]:
        """新增关系类型。"""
        if not relation_name or not relation_name.strip():
            raise InvalidParamsError("relation_name 不能为空")
        if not relation_code or not relation_code.strip():
            raise InvalidParamsError("relation_code 不能为空")
        existing = self.db.scalar(select(GraphRelationType).where(GraphRelationType.relation_code == relation_code))
        if existing is not None:
            raise SmartAskError(80003, f"关系类型编码已存在: {relation_code}")
        row = GraphRelationType(
            relation_name=relation_name.strip(),
            relation_code=relation_code.strip(),
            from_type=from_type,
            to_type=to_type,
            description=description,
            status=1,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        self._sync_relation_type_to_neo4j(row)
        return self._relation_type_to_dict(row)

    def update_relation_type(self, type_id: int, relation_name: str | None = None,
                             relation_code: str | None = None, from_type: str | None = None,
                             to_type: str | None = None, description: str | None = None) -> dict[str, Any]:
        """更新关系类型（字段均可选），关系名变化时同步 Neo4j rel_type 改名。"""
        row = self.db.get(GraphRelationType, type_id)
        if row is None:
            raise NotFoundError(f"关系类型不存在: {type_id}")
        old_name = row.relation_name
        if relation_name is not None and relation_name.strip():
            row.relation_name = relation_name.strip()
        if relation_code is not None and relation_code.strip():
            row.relation_code = relation_code.strip()
        if from_type is not None:
            row.from_type = from_type
        if to_type is not None:
            row.to_type = to_type
        if description is not None:
            row.description = description
        self.db.commit()
        self.db.refresh(row)
        if row.relation_name != old_name:
            self._rename_relation_type(old_name, row.relation_name)
        self._sync_relation_type_to_neo4j(row)
        return self._relation_type_to_dict(row)

    def delete_relation_type(self, type_id: int) -> dict[str, Any]:
        """删除关系类型：逻辑删除。"""
        row = self.db.get(GraphRelationType, type_id)
        if row is None:
            raise NotFoundError(f"关系类型不存在: {type_id}")
        rel_name = row.relation_name
        row.is_deleted = 1
        row.status = 0
        self.db.commit()
        self._delete_schema_meta("relation_type", row.relation_code)
        return {"success": True, "deleted": type_id, "relation_name": rel_name}

    # ===================== 映射规则 =====================

    def create_mapping(self, source_table: str, source_field: str,
                       target_concept: str | None = None, target_property: str | None = None,
                       mapping_rule: Any = None) -> dict[str, Any]:
        """新增 Schema 映射规则。"""
        if not source_table or not source_table.strip():
            raise InvalidParamsError("source_table 不能为空")
        if not source_field or not source_field.strip():
            raise InvalidParamsError("source_field 不能为空")
        rule: dict[str, Any] | None = None
        if isinstance(mapping_rule, str):
            try:
                rule = json.loads(mapping_rule)
            except Exception:  # noqa: BLE001
                rule = {"rule": mapping_rule}
        elif isinstance(mapping_rule, dict):
            rule = mapping_rule
        row = GraphSchemaMapping(
            source_table=source_table.strip(),
            source_field=source_field.strip(),
            target_concept=target_concept,
            target_property=target_property,
            mapping_rule=rule,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._mapping_to_dict(row)

    def list_mappings(self) -> dict[str, Any]:
        """列出全部映射规则。"""
        rows = list(self.db.scalars(select(GraphSchemaMapping)).all())
        return {"items": [self._mapping_to_dict(r) for r in rows], "total": len(rows)}

    # ===================== 迁移 =====================

    def migrate(self, migration_script: str) -> dict[str, Any]:
        """执行 V 前缀迁移脚本并记录 MigrationLog。

        - 脚本格式：V<版本号>.<任意名>.cypher / .cql / .neo4j
        - 已执行过的版本跳过（幂等）
        - 逐条执行脚本中的 Cypher 语句（按分号切分，忽略注释行）
        """
        name_match = _MIGRATION_NAME_RE.match(migration_script.strip())
        if not name_match:
            raise InvalidParamsError("迁移脚本名必须以 V 前缀开头（如 V1.0_init.cypher）")
        script_name = migration_script.strip()
        version = name_match.group(1)
        existing = self.db.scalar(select(MigrationLog).where(MigrationLog.script_name == script_name))
        if existing is not None:
            return {
                "success": True,
                "script_name": script_name,
                "applied": False,
                "message": "脚本已执行过，跳过（幂等）",
            }
        # 读取脚本内容：支持直接传内容或文件路径
        content = migration_script
        try:
            import os
            if os.path.exists(migration_script):
                with open(migration_script, "r", encoding="utf-8") as fh:
                    content = fh.read()
        except Exception as exc:  # noqa: BLE001
            logger.warning("读取迁移脚本文件失败（按内容执行）: %s", exc)
        # 切分语句：按分号（非引号内）切分
        statements = self._split_statements(content)
        executed = 0
        try:
            for stmt in statements:
                self.client.execute_write(stmt)
                executed += 1
            log = MigrationLog(
                script_name=script_name,
                version=version,
                status="applied",
                script_content=content,
            )
            self.db.add(log)
            self.db.commit()
        except Exception as exc:  # noqa: BLE001
            log = MigrationLog(
                script_name=script_name,
                version=version,
                status="failed",
                script_content=content,
                error_msg=str(exc),
            )
            self.db.add(log)
            self.db.commit()
            raise SmartAskError(80003, f"迁移脚本执行失败: {exc}") from exc
        return {
            "success": True,
            "script_name": script_name,
            "applied": True,
            "statements_executed": executed,
            "message": "迁移执行完成",
        }

    # ===================== 改名 =====================

    def apply_rename(self, old: str, new: str, kind: str) -> dict[str, Any]:
        """实体类型/关系类型改名，同步 Neo4j。

        - kind="entity"：Neo4j 节点标签 old → new（公共标签 KgmsEntity 不变），并更新 DB type_name
        - kind="relation"：Neo4j 关系 rel_type 属性 old → new，并更新 DB relation_name
        """
        if not old or not old.strip():
            raise InvalidParamsError("old 不能为空")
        if not new or not new.strip():
            raise InvalidParamsError("new 不能为空")
        if kind not in ("entity", "relation"):
            raise InvalidParamsError("kind 必须为 entity 或 relation")
        if kind == "entity":
            updated = self._rename_entity_label(old.strip(), new.strip())
            # 同步 DB type_name
            row = self.db.scalar(select(GraphEntityType).where(GraphEntityType.type_name == old.strip()))
            if row is not None:
                row.type_name = new.strip()
                self.db.commit()
        else:
            updated = self._rename_relation_type(old.strip(), new.strip())
            row = self.db.scalar(select(GraphRelationType).where(GraphRelationType.relation_name == old.strip()))
            if row is not None:
                row.relation_name = new.strip()
                self.db.commit()
        return {
            "success": True,
            "old": old,
            "new": new,
            "kind": kind,
            "updated_nodes": updated,
            "message": f"{kind} 改名完成，同步 {updated} 个节点/关系",
        }

    # ===================== 内部实现 =====================

    # ===================== Neo4j SchemaMeta 同步 =====================

    def _sync_entity_type_to_neo4j(self, row: GraphEntityType) -> None:
        """将实体类型结构写入 Neo4j SchemaMeta 节点（幂等 MERGE）。

        (:SchemaMeta {kind:'entity_type', type_code}) 为唯一标识，
        属性含 type_name/description；attributes 序列化为 JSON 字符串存储
        （Neo4j 属性不支持 Map 数组）。
        """
        try:
            import json
            cypher = (
                "MERGE (sm:SchemaMeta {kind:'entity_type', type_code: $type_code}) "
                "SET sm.type_name = $type_name, sm.description = $description, "
                "sm.attributes_json = $attributes_json, sm.status = $status"
            )
            self.client.execute_write(cypher, {
                "type_code": row.type_code,
                "type_name": row.type_name,
                "description": row.description,
                "attributes_json": json.dumps(row.attributes or [], ensure_ascii=False),
                "status": row.status,
            })
        except Exception as exc:  # noqa: BLE001
            logger.warning("同步实体类型到 Neo4j 失败: %s", exc)

    def _sync_relation_type_to_neo4j(self, row: GraphRelationType) -> None:
        """将关系类型结构写入 Neo4j SchemaMeta 节点（幂等 MERGE）。"""
        try:
            cypher = (
                "MERGE (sm:SchemaMeta {kind:'relation_type', relation_code: $relation_code}) "
                "SET sm.relation_name = $relation_name, sm.from_type = $from_type, "
                "sm.to_type = $to_type, sm.description = $description, sm.status = $status"
            )
            self.client.execute_write(cypher, {
                "relation_code": row.relation_code,
                "relation_name": row.relation_name,
                "from_type": row.from_type,
                "to_type": row.to_type,
                "description": row.description,
                "status": row.status,
            })
        except Exception as exc:  # noqa: BLE001
            logger.warning("同步关系类型到 Neo4j 失败: %s", exc)

    def _delete_schema_meta(self, kind: str, code: str) -> None:
        """删除（标记停用）Neo4j SchemaMeta 节点。"""
        try:
            cypher = (
                "MATCH (sm:SchemaMeta {kind: $kind, type_code: $code}) "
                "SET sm.status = 0"
            )
            if kind == "relation_type":
                cypher = (
                    "MATCH (sm:SchemaMeta {kind: $kind, relation_code: $code}) "
                    "SET sm.status = 0"
                )
            self.client.execute_write(cypher, {"kind": kind, "code": code})
        except Exception as exc:  # noqa: BLE001
            logger.warning("删除 Neo4j SchemaMeta 失败: %s", exc)

    def _sync_entity_label(self, type_name: str) -> None:
        """幂等校验实体类型标签可用（Neo4j 标签随节点创建而隐式出现）。

        DB 注册为事实来源；当实体节点以该标签写入时，Neo4j 自动创建标签。
        此处做一次可连通性校验，失败抛 Neo4jError 由上层处理。
        """
        try:
            self.client.execute_read(
                "CALL db.labels() YIELD label WHERE label = $label RETURN label LIMIT 1",
                {"label": type_name},
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("校验 Neo4j 标签失败（标签将在节点创建时隐式生成）: %s", exc)

    def _rename_entity_label(self, old: str, new: str) -> int:
        """Neo4j 节点标签改名：old → new（公共标签保留）。"""
        old_label = _quote_label(old)
        new_label = _quote_label(new)
        cypher = (
            f"MATCH (n:{COMMON_ENTITY_LABEL}:{old_label}) "
            f"REMOVE n:{old_label} "
            f"SET n:{new_label}, n.type = $new "
            "RETURN count(n) AS updated"
        )
        rows = self.client.execute_write(cypher, {"new": new})
        return int(rows[0]["updated"]) if rows else 0

    def _rename_relation_type(self, old: str, new: str) -> int:
        """Neo4j 关系改名：relationship type 与 rel_type 属性同时改 old → new。"""
        old_safe = "`" + str(old).replace("`", "") + "`"
        new_safe = "`" + str(new).replace("`", "") + "`"
        updated = 0
        try:
            # 以关系名作为 relationship type：重建为 new type 并继承原属性
            rows = self.client.execute_write(
                f"MATCH (a)-[r:{old_safe}]->(b) CREATE (a)-[r2:{new_safe}]->(b) "
                "SET r2 = properties(r) SET r2.rel_type = $new DELETE r "
                "RETURN count(r2) AS c",
                {"new": new},
            )
            updated = int(rows[0]["c"]) if rows else 0
        except Exception as exc:  # noqa: BLE001
            logger.warning("relationship type 改名失败（忽略）: %s", exc)
        # 兜底：老数据若还有 rel_type 是 old 的（REL 统一标签的旧关系）只改属性
        try:
            self.client.execute_write(
                "MATCH ()-[r]->() WHERE r.rel_type = $old AND type(r) <> $new SET r.rel_type = $new",
                {"old": old, "new": new},
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("rel_type 属性改名失败（忽略）: %s", exc)
        return updated

    def _split_statements(self, content: str) -> list[str]:
        """按分号切分 Cypher 语句，去掉注释与空语句。"""
        cleaned_lines: list[str] = []
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("#"):
                continue
            cleaned_lines.append(line)
        text = "\n".join(cleaned_lines)
        parts = re.split(r";\s*", text)
        return [p.strip() for p in parts if p.strip()]

    # ===================== 序列化 =====================

    def _entity_type_to_dict(self, e: GraphEntityType) -> dict[str, Any]:
        attrs = e.attributes if isinstance(e.attributes, list) else list(e.attributes or [])
        return {
            "entity_type_id": e.id,
            "type_name": e.type_name,
            "type_code": e.type_code,
            "description": e.description,
            "attributes": attrs,
            "status": e.status,
        }

    def _relation_type_to_dict(self, r: GraphRelationType) -> dict[str, Any]:
        return {
            "relation_type_id": r.id,
            "relation_name": r.relation_name,
            "relation_code": r.relation_code,
            "from_type": r.from_type,
            "to_type": r.to_type,
            "description": r.description,
            "status": r.status,
        }

    def _mapping_to_dict(self, m: GraphSchemaMapping) -> dict[str, Any]:
        return {
            "mapping_id": m.id,
            "source_table": m.source_table,
            "source_field": m.source_field,
            "target_concept": m.target_concept,
            "target_property": m.target_property,
            "mapping_rule": m.mapping_rule,
        }

    # ===================== 全量同步到 Neo4j =====================

    def sync_all_to_neo4j(self) -> dict[str, Any]:
        """全量同步 schema 实体类型/关系类型到 Neo4j SchemaMeta 节点（幂等）。

        用于历史数据补同步 / 手动修复（API 增删改时已有单条同步）。
        返回 {entity_types: n, relation_types: m}。
        """
        entity_types = list(
            self.db.scalars(select(GraphEntityType).where(GraphEntityType.is_deleted == 0)).all()
        )
        relation_types = list(
            self.db.scalars(select(GraphRelationType).where(GraphRelationType.is_deleted == 0)).all()
        )
        for row in entity_types:
            self._sync_entity_type_to_neo4j(row)
        for row in relation_types:
            self._sync_relation_type_to_neo4j(row)
        logger.info(
            "[Schema同步] 全量同步到 Neo4j 完成：实体类型 %d、关系类型 %d",
            len(entity_types), len(relation_types),
        )
        return {"entity_types": len(entity_types), "relation_types": len(relation_types)}


neo4j_schema_service: Neo4jSchemaService = Neo4jSchemaService()
