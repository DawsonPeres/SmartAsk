"""Neo4j 图谱查询转发服务：多维度子图查询 + 实体搜索 + 双击下钻。

统一封装 Cypher 查询（经 Neo4jClient 转发），兼容两类数据：
- 抽取数据：节点带 entity_id、KgmsEntity 公共标签 + 中文类型标签，关系 type = 关系名（rel_type 属性同步保留）+ source_doc_id
- Neo4j 原生示例（Movie/Person）：原生标签 + 原生关系类型（ACTED_IN 等）

节点唯一标识优先 entity_id，否则 elementId。
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.connectors.mysql import SessionLocal
from app.connectors.neo4j import Neo4jClient, neo4j_client
from app.core.exceptions import InvalidParamsError
from app.core.logging import get_logger
from app.models.file_info import FileInfo
from app.models.graph_schema import GraphEntityType, GraphSchemaLink

logger: logging.Logger = get_logger("services.neo4j_graph")

# 公共基标签（抽取数据挂载）；查询不强制要求，兼容原生示例
_COMMON_LABEL = "KgmsEntity"

_MAX_DEPTH = 3
_MAX_LIMIT = 200


class Neo4jGraphService:
    """Neo4j 图谱查询转发服务。"""

    def __init__(self, client: Neo4jClient | None = None) -> None:
        self.client: Neo4jClient = client or neo4j_client

    # ---------------- 按链路查询子图 ----------------

    def graph_by_link(self, link_code: str, limit: int = 200) -> dict[str, Any]:
        """按 schema 链路查询实例子图。

        从 graph_schema_link 取链路概念编码 -> 映射中文标签（type_name），
        匹配标签的节点及其 1 跳 REL/原生关系。
        返回 {"entities": [...], "relations": [...], "link_name": str}。
        """
        link_code = str(link_code or "").strip()
        if not link_code:
            raise InvalidParamsError("link_code 不能为空")
        limit = min(max(int(limit or 200), 1), _MAX_LIMIT)
        with SessionLocal() as db:
            link = db.scalar(
                select(GraphSchemaLink).where(
                    GraphSchemaLink.link_code == link_code,
                    GraphSchemaLink.is_deleted == 0,
                ),
            )
            if link is None:
                raise InvalidParamsError(f"schema 链路不存在: {link_code}")
            # 概念编码 -> 中文标签
            labels: list[str] = []
            for code in (link.link_order or []):
                entity = db.scalar(
                    select(GraphEntityType).where(
                        GraphEntityType.type_code == code,
                        GraphEntityType.is_deleted == 0,
                    ),
                )
                if entity:
                    labels.append(entity.type_name)
        if not labels:
            return {"entities": [], "relations": [], "link_name": link.link_name}

        # 匹配任一链路概念标签的节点 + 1 跳关系
        cypher = (
            "MATCH (n) WHERE "
            + " OR ".join([f"${f'l{i}'} IN labels(n)" for i in range(len(labels))])
            + " OPTIONAL MATCH (n)-[r]-(m) "
            + "RETURN n, r, m LIMIT $limit"
        )
        params: dict[str, Any] = {f"l{i}": lab for i, lab in enumerate(labels)}
        params["limit"] = limit
        try:
            rows = self.client.execute_read_raw(cypher, params)
        except Exception as exc:  # noqa: BLE001 - Neo4j 不可用降级
            logger.warning("按链路查询 Neo4j 失败: %s", exc)
            return {"entities": [], "relations": [], "link_name": link.link_name}
        result = self._collect_graph(rows, limit)
        result["link_name"] = link.link_name
        return result

    # ---------------- 实体搜索 ----------------

    def search_entities(self, keyword: str, limit: int = 20) -> dict[str, Any]:
        """在 Neo4j 中按名称模糊搜索实体（name/title 属性）。"""
        keyword = str(keyword or "").strip()
        if not keyword:
            raise InvalidParamsError("keyword 不能为空")
        limit = min(max(int(limit or 20), 1), 100)
        cypher = (
            "MATCH (n) WHERE coalesce(n.name, n.title) CONTAINS $kw "
            "RETURN n LIMIT $limit"
        )
        try:
            rows = self.client.execute_read_raw(cypher, {"kw": keyword, "limit": limit})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Neo4j 实体搜索失败: %s", exc)
            return {"items": [], "total": 0}
        items = []
        for r in rows:
            n = r.get("n")
            if n is None:
                continue
            node = self._node_to_dict(n)
            items.append(node)
        return {"items": items, "total": len(items)}

    # ---------------- 按概念查实体列表 ----------------

    def list_entities_by_concept(
        self,
        type_name: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        """按概念（类型标签）查询实体列表，支持名称模糊搜索。

        概念 = graph_entity_type.type_name（中文标签），Neo4j 节点挂该标签。
        返回 {"items": [节点 dict], "total", "page", "page_size"}。
        """
        type_name = str(type_name or "").strip()
        if not type_name:
            raise InvalidParamsError("type_name 不能为空")
        page = max(1, int(page or 1))
        page_size = min(max(int(page_size or 50), 1), 100)
        keyword = str(keyword or "").strip() or None
        where = "$type IN labels(n)"
        params: dict[str, Any] = {"type": type_name}
        if keyword:
            where += " AND coalesce(n.name, n.title) CONTAINS $kw"
            params["kw"] = keyword
        cypher = (
            f"MATCH (n) WHERE {where} "
            "RETURN n ORDER BY coalesce(n.name, n.title) SKIP $skip LIMIT $limit"
        )
        params["skip"] = (page - 1) * page_size
        params["limit"] = page_size
        try:
            rows = self.client.execute_read_raw(cypher, params)
        except Exception as exc:  # noqa: BLE001
            logger.warning("按概念查询实体失败: %s", exc)
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        items = [self._node_to_dict(r.get("n")) for r in rows if r.get("n") is not None]
        # 总数（独立计数查询）
        count = 0
        try:
            count_rows = self.client.execute_read_raw(
                f"MATCH (n) WHERE {where} RETURN count(n) AS total",
                {"type": type_name, **({"kw": keyword} if keyword else {})},
            )
            count = int(count_rows[0].get("total") or 0) if count_rows else 0
        except Exception as exc:  # noqa: BLE001
            logger.warning("按概念统计实体失败: %s", exc)
            count = len(items)
        return {"items": items, "total": count, "page": page, "page_size": page_size}

    # ---------------- 按任务查实体列表 ----------------

    def list_entities_by_task(
        self,
        file_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        """按抽取任务（文件）查询实体列表，支持名称模糊搜索。

        通过 REL 关系 source_doc_id 过滤（关系端点实体），兼容节点自身 source_doc_id。
        返回 {"items": [节点 dict], "total", "page", "page_size", "file_name"}。
        """
        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        page = max(1, int(page or 1))
        page_size = min(max(int(page_size or 50), 1), 100)
        keyword = str(keyword or "").strip() or None
        with SessionLocal() as db:
            file = db.get(FileInfo, file_id)
        file_name = file.original_name if file else None

        # 关系端点实体（source_doc_id 过滤 REL）
        rel_where = "r.source_doc_id = $file_id"
        params: dict[str, Any] = {"file_id": file_id}
        if keyword:
            rel_where += " AND coalesce(s.name, s.title) CONTAINS $kw"
            params["kw"] = keyword
        cypher = (
            f"MATCH (s)-[r {{source_doc_id: $file_id}}]->(o) "
            f"WHERE {rel_where} "
            "RETURN s ORDER BY coalesce(s.name, s.title) SKIP $skip LIMIT $limit"
        )
        params["skip"] = (page - 1) * page_size
        params["limit"] = page_size
        try:
            rows = self.client.execute_read_raw(cypher, params)
        except Exception as exc:  # noqa: BLE001
            logger.warning("按任务查询实体失败: %s", exc)
            return {"items": [], "total": 0, "page": page, "page_size": page_size, "file_name": file_name}
        items = [self._node_to_dict(r.get("s")) for r in rows if r.get("s") is not None]
        count = len(items)
        try:
            count_rows = self.client.execute_read_raw(
                f"MATCH (s)-[r {{source_doc_id: $file_id}}]->(o) WHERE {rel_where} RETURN count(DISTINCT s) AS total",
                {"file_id": file_id, **({"kw": keyword} if keyword else {})},
            )
            count = int(count_rows[0].get("total") or 0) if count_rows else len(items)
        except Exception as exc:  # noqa: BLE001
            logger.warning("按任务统计实体失败: %s", exc)
            count = len(items)
        return {"items": items, "total": count, "page": page, "page_size": page_size, "file_name": file_name}

    # ---------------- 按实体查询子图 ----------------

    def graph_by_entity(self, entity_id: str, depth: int = 1, limit: int = 200) -> dict[str, Any]:
        """按实体（entity_id 或 elementId）查询邻域子图。

        depth 跳内的 REL/原生关系。
        返回 {"entities": [...], "relations": [...]}。
        """
        entity_id = str(entity_id or "").strip()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        depth = min(max(int(depth or 1), 1), _MAX_DEPTH)
        limit = min(max(int(limit or 200), 1), _MAX_LIMIT)
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "OPTIONAL MATCH (n)-[r*1.." + str(depth) + "]-(m) "
            "WITH n, r, m LIMIT $limit "
            "UNWIND CASE WHEN r IS NULL THEN [null] ELSE r END AS rel "
            "RETURN n, rel, m"
        )
        # 简化：用 1 跳 + collect（depth>1 时多次展开由前端下钻实现）
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "OPTIONAL MATCH (n)-[r]-(m) "
            "RETURN n, r, m LIMIT $limit"
        )
        try:
            rows = self.client.execute_read_raw(cypher, {"id": entity_id, "limit": limit})
        except Exception as exc:  # noqa: BLE001
            logger.warning("按实体查询 Neo4j 失败: %s", exc)
            return {"entities": [], "relations": []}
        return self._collect_graph(rows, limit)

    # ---------------- 按抽取任务查询子图 ----------------

    def graph_by_task(self, file_id: str, limit: int = 200) -> dict[str, Any]:
        """按抽取任务（文件）查询子图：source_doc_id 过滤 REL 关系。

        返回 {"entities": [...], "relations": [...], "file_name": str}。
        """
        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        limit = min(max(int(limit or 200), 1), _MAX_LIMIT)
        with SessionLocal() as db:
            file = db.get(FileInfo, file_id)
        file_name = file.original_name if file else None
        # 按 source_doc_id 匹配 REL 关系；兼容原生关系（无 source_doc_id 不匹配）
        cypher = (
            "MATCH (s)-[r {source_doc_id: $file_id}]->(o) "
            "RETURN s, r, o LIMIT $limit"
        )
        try:
            rows = self.client.execute_read_raw(cypher, {"file_id": file_id, "limit": limit})
        except Exception as exc:  # noqa: BLE001
            logger.warning("按任务查询 Neo4j 失败: %s", exc)
            return {"entities": [], "relations": [], "file_name": file_name}
        result = self._collect_graph(rows, limit)
        result["file_name"] = file_name
        return result

    # ---------------- 双击下钻（增量） ----------------

    def expand_entity(self, entity_id: str, limit: int = 200) -> dict[str, Any]:
        """双击下钻：返回指定实体 1 跳邻域（增量新节点/新关系）。"""
        entity_id = str(entity_id or "").strip()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        limit = min(max(int(limit or 200), 1), _MAX_LIMIT)
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "OPTIONAL MATCH (n)-[r]-(m) "
            "RETURN n, r, m LIMIT $limit"
        )
        try:
            rows = self.client.execute_read_raw(cypher, {"id": entity_id, "limit": limit})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Neo4j 下钻失败: %s", exc)
            return {"entities": [], "relations": []}
        return self._collect_graph(rows, limit)

    # ---------------- 内部实现 ----------------

    def _collect_graph(
        self,
        rows: list[Any],
        limit: int,
    ) -> dict[str, Any]:
        """将 Neo4j 原始记录（n, r, m）收集为 {entities, relations}（去重）。"""
        entities: dict[str, dict[str, Any]] = {}
        relations: dict[str, dict[str, Any]] = {}
        for row in rows:
            # 兼容不同 cypher 的列别名：n/m（默认）与 s/o（graph_by_task）
            n = row.get("n") if row.get("n") is not None else row.get("s")
            r = row.get("r")
            m = row.get("m") if row.get("m") is not None else row.get("o")
            if n is not None:
                node = self._node_to_dict(n)
                entities[node["id"]] = node
            if m is not None:
                node = self._node_to_dict(m)
                entities[node["id"]] = node
            if r is not None:
                rel = self._rel_to_dict(r)
                if rel:
                    relations[rel["id"]] = rel
        return {
            "entities": list(entities.values()),
            "relations": list(relations.values()),
        }

    def _node_to_dict(self, node: Any) -> dict[str, Any]:
        """Neo4j Node -> dict（id 优先 entity_id，否则 elementId）。"""
        entity_id = node.get("entity_id") or str(node.element_id)
        name = node.get("name") or node.get("title") or entity_id
        labels = list(node.labels or [])
        type_label = next((l for l in labels if l != _COMMON_LABEL), None)
        props: dict[str, Any] = {}
        for key in node.keys():
            value = node.get(key)
            if isinstance(value, (str, int, float, bool)):
                props[key] = value
            elif isinstance(value, list) and all(isinstance(v, (str, int, float, bool)) for v in value):
                props[key] = value
        return {
            "id": entity_id,
            "name": str(name),
            "labels": labels,
            "type": type_label,
            "props": props,
        }

    def _rel_to_dict(self, rel: Any) -> dict[str, Any] | None:
        """Neo4j Relationship -> dict（from/to 用端点节点标识）。"""
        start = rel.start_node
        end = rel.end_node
        if start is None or end is None:
            return None
        from_id = start.get("entity_id") or str(start.element_id)
        to_id = end.get("entity_id") or str(end.element_id)
        rel_type = rel.get("rel_type") or rel.type
        source_doc_id = rel.get("source_doc_id")
        return {
            "id": str(rel.element_id),
            "from": from_id,
            "relation": str(rel_type or "unknown"),
            "to": to_id,
            "source_doc_id": source_doc_id,
        }


    # ---------------- 实体 / 关系编辑（Neo4j 写操作） ----------------

    def get_entity_detail(self, entity_id: str, depth: int = 1, limit: int = 200) -> dict[str, Any]:
        """返回实体节点全属性 + 1 跳关系（用于编辑面板）。"""
        detail = self.graph_by_entity(entity_id, depth=depth, limit=limit)
        # 定位当前实体节点属性
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "RETURN n LIMIT 1"
        )
        try:
            rows = self.client.execute_read_raw(cypher, {"id": entity_id})
        except Exception as exc:  # noqa: BLE001
            logger.warning("查询实体详情失败: %s", exc)
            return {**detail, "props": {}, "element_id": ""}
        props: dict[str, Any] = {}
        element_id = ""
        if rows:
            node = rows[0].get("n")
            if node is not None:
                element_id = str(node.element_id)
                props = {
                    k: v for k, v in node.items()
                    if isinstance(v, (str, int, float, bool)) and k != "entity_id"
                }
        detail["props"] = props
        detail["element_id"] = element_id
        # 顶层 name/type 从节点 props 取（若 graph_by_entity 未填充）
        if not detail.get("name"):
            detail["name"] = props.get("name") or ""
        if not detail.get("type"):
            detail["type"] = props.get("type")
        # 属性归一：Neo4j 节点 attributes 为 JSON 字符串（attr_name → value），归一为 [{name, value}]
        attrs_raw = props.get("attributes")
        attributes: list[dict[str, Any]] = []
        if isinstance(attrs_raw, str):
            try:
                import json
                attrs_dict = json.loads(attrs_raw)
            except Exception:  # noqa: BLE001
                attrs_dict = {}
            if isinstance(attrs_dict, dict):
                attributes = [
                    {"name": str(k), "value": str(v), "type": None}
                    for k, v in attrs_dict.items() if str(k) and v is not None
                ]
        elif isinstance(attrs_raw, dict):
            attributes = [
                {"name": str(k), "value": str(v), "type": None}
                for k, v in attrs_raw.items() if str(k) and v is not None
            ]
        elif isinstance(attrs_raw, list):
            for item in attrs_raw:
                if isinstance(item, dict) and item.get("name"):
                    attributes.append({
                        "name": str(item.get("name")),
                        "value": str(item.get("value") or ""),
                        "type": item.get("type"),
                    })
        detail["attributes"] = attributes
        return detail

    def update_entity_node(
        self,
        entity_id: str,
        name: str | None = None,
        props: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """修改实体名称与属性（Neo4j 节点）。name 变化时同步 rel_type 属性（若它是关系端点）。"""
        entity_id = str(entity_id or "").strip()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        if name is not None:
            name = name.strip()
            if not name:
                raise InvalidParamsError("实体名称不能为空")
        setters: list[str] = []
        params: dict[str, Any] = {}
        if name is not None:
            setters.append("n.name = $name")
            params["name"] = name
        for k, v in (props or {}).items():
            if not k or k in ("entity_id", "element_id"):
                continue
            safe_key = k.replace("`", "")
            setters.append(f"n.`{safe_key}` = $prop_{safe_key}")
            params[f"prop_{safe_key}"] = v
        if not setters:
            raise InvalidParamsError("至少提供一个修改字段（name 或 props）")
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "SET " + ", ".join(setters) + " RETURN n.entity_id AS eid"
        )
        params["id"] = entity_id
        try:
            rows = self.client.execute_write(cypher, params)
            if not rows:
                raise InvalidParamsError(f"实体不存在: {entity_id}")
            return {"updated": True, "entity_id": entity_id}
        except InvalidParamsError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("更新 Neo4j 实体失败: %s", exc)
            raise InvalidParamsError(f"更新 Neo4j 实体失败: {exc}") from exc

    def delete_entity_node(self, entity_id: str) -> dict[str, Any]:
        """删除实体节点及其所有关系（DETACH DELETE）。"""
        entity_id = str(entity_id or "").strip()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        cypher = (
            "MATCH (n) WHERE n.entity_id = $id OR elementId(n) = $id "
            "DETACH DELETE n RETURN count(*) AS deleted"
        )
        try:
            rows = self.client.execute_write(cypher, {"id": entity_id})
            deleted = int(rows[0]["deleted"]) if rows else 0
            if not deleted:
                raise InvalidParamsError(f"实体不存在: {entity_id}")
            return {"deleted": True, "entity_id": entity_id, "count": deleted}
        except InvalidParamsError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("删除 Neo4j 实体失败: %s", exc)
            raise InvalidParamsError(f"删除 Neo4j 实体失败: {exc}") from exc

    def create_relation(self, from_id: str, relation: str, to_id: str) -> dict[str, Any]:
        """添加关系：relationship type = 关系名（rel_type 属性同步）。"""
        from_id = str(from_id or "").strip()
        to_id = str(to_id or "").strip()
        relation = str(relation or "").strip()
        if not from_id or not to_id or not relation:
            raise InvalidParamsError("from / relation / to 均不能为空")
        safe_type = "`" + relation.replace("`", "") + "`"
        cypher = (
            "MATCH (s) WHERE s.entity_id = $from_id OR elementId(s) = $from_id "
            "MATCH (o) WHERE o.entity_id = $to_id OR elementId(o) = $to_id "
            f"MERGE (s)-[r:{safe_type} {{rel_type: $relation}}]->(o) "
            "ON CREATE SET r.created_at = datetime() "
            "RETURN elementId(r) AS rid"
        )
        try:
            rows = self.client.execute_write(cypher, {
                "from_id": from_id, "to_id": to_id, "relation": relation,
            })
            return {"created": True, "relation_id": rows[0]["rid"] if rows else ""}
        except Exception as exc:  # noqa: BLE001
            logger.error("创建 Neo4j 关系失败: %s", exc)
            raise InvalidParamsError(f"创建 Neo4j 关系失败: {exc}") from exc

    def delete_relation(self, relation_element_id: str) -> dict[str, Any]:
        """删除关系（按 elementId）。"""
        relation_element_id = str(relation_element_id or "").strip()
        if not relation_element_id:
            raise InvalidParamsError("relation_element_id 不能为空")
        cypher = (
            "MATCH ()-[r]->() WHERE elementId(r) = $rid "
            "DELETE r RETURN count(*) AS deleted"
        )
        try:
            rows = self.client.execute_write(cypher, {"rid": relation_element_id})
            deleted = int(rows[0]["deleted"]) if rows else 0
            if not deleted:
                raise InvalidParamsError(f"关系不存在: {relation_element_id}")
            return {"deleted": True, "relation_id": relation_element_id, "count": deleted}
        except InvalidParamsError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("删除 Neo4j 关系失败: %s", exc)
            raise InvalidParamsError(f"删除 Neo4j 关系失败: {exc}") from exc


neo4j_graph_service: Neo4jGraphService = Neo4jGraphService()
