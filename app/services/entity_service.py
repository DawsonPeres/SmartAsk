"""实体对齐服务：FMM 正向最大匹配 + 同义词扩展 + 消歧 + 匹配接口。

- align(text, knowledge_id)：对文本做实体识别，返回 [{name, type, confidence}]
- disambiguate(entity_id, entity_name)：候选实体消歧
- matching(match_fields)：按字段做同义词匹配
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.connectors.neo4j import Neo4jClient, neo4j_client
from app.core.exceptions import InvalidParamsError, NotFoundError
from app.core.logging import get_logger
from app.models.extraction import (
    FileExtractionAttribute,
    FileExtractionConcept,
    FileExtractionEntity,
)
from app.models.graph_schema import GraphEntityType
from app.utils.ids import generate_id
from app.utils.similarity import levenshtein_ratio
from app.utils.text import normalize_text

logger: logging.Logger = get_logger("services.entity_align")

MAX_WORD_LEN: int = 12  # 中文实体最长匹配窗口


def _quote_label(label: str) -> str:
    return "`" + label.replace("`", "") + "`"


def fmm_tokenize(text: str, max_len: int = MAX_WORD_LEN) -> list[str]:
    """FMM 正向最大匹配：按最大词长从左向右切分（无词典时按字符窗口切分）。"""
    if not text:
        return []
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        end = min(i + max_len, n)
        # 简单启发：优先取连续非标点段（中文/字母数字），标点单独成词
        token = text[i:end]
        tokens.append(token)
        i = end
    return tokens


class EntityService:
    """实体对齐与匹配服务。"""

    def __init__(self, db: Session | None = None, client: Neo4jClient | None = None) -> None:
        self.db: Session = db or SessionLocal()
        self.client: Neo4jClient = client or neo4j_client

    # ===================== 实体对齐 =====================

    def align(self, text: str, knowledge_id: int | None = None) -> dict[str, Any]:
        """FMM 正向最大匹配 + 同义词扩展识别实体。

        返回 {"entities": [{name, type, confidence, entity_id}], "matched": bool}
        """
        if not text or not text.strip():
            return {"entities": [], "matched": False}
        text = text.strip()
        # 1) 加载词典（DB 实体 + Neo4j 实体名），按长度降序便于最大匹配
        dictionary: list[dict[str, Any]] = self._load_dictionary(knowledge_id)
        if not dictionary:
            return {"entities": [], "matched": False, "reason": "词典为空"}

        # 2) 按长度降序排序，FMM 匹配
        dictionary.sort(key=lambda d: len(d["name"]), reverse=True)
        matched_entities: list[dict[str, Any]] = []
        consumed = set()
        i = 0
        n = len(text)
        while i < n:
            best: dict[str, Any] | None = None
            for entry in dictionary:
                name = entry["name"]
                if not name:
                    continue
                if text.startswith(name, i):
                    if best is None or len(name) > len(best["name"]):
                        best = entry
            if best is not None:
                hit = self._build_entity(best, confidence=1.0, matched_in=text)
                if hit["name"] not in consumed:
                    matched_entities.append(hit)
                    consumed.add(hit["name"])
                i += len(best["name"])
            else:
                i += 1

        # 3) 同义词扩展：对匹配到的实体名扩展其同义词（在文本中出现的同义词也计入）
        expanded: list[dict[str, Any]] = []
        for m in matched_entities:
            expanded.append(m)
            for syn in (m.get("synonyms") or []):
                if syn and syn != m["name"] and syn in text and syn not in consumed:
                    expanded.append(self._build_entity(
                        {"name": syn, "type": m["type"], "entity_id": m.get("entity_id")},
                        confidence=0.9,
                        matched_in=text,
                    ))
                    consumed.add(syn)
        return {"entities": expanded, "matched": bool(expanded)}

    def disambiguate(self, entity_id: str, entity_name: str | None = None) -> dict[str, Any]:
        """实体消歧：对同名候选按上下文/同义词给出推荐。

        返回 {"entity_id", "entity_name", "tag", "synonyms", "confidence", "recommended", "candidates"}
        """
        entity = self.db.get(FileExtractionEntity, entity_id)
        if entity is None:
            raise NotFoundError(f"实体不存在: {entity_id}")
        candidates: list[dict[str, Any]] = []
        # 同名词典候选（DB + Neo4j）
        same_name = self._find_same_name(entity.entity_name, exclude=entity_id)
        candidates = same_name
        synonyms = entity.synonyms if isinstance(entity.synonyms, list) else list(entity.synonyms or [])
        # 置信度：有同义词/描述/片段 → 更高
        confidence = 1.0
        if entity.description or entity.fragment:
            confidence = 0.95
        elif not synonyms:
            confidence = 0.6
        return {
            "entity_id": entity.entity_id,
            "entity_name": entity.entity_name,
            "tag": entity.tag,
            "synonyms": synonyms,
            "confidence": confidence,
            "recommended": True,
            "candidates": candidates,
        }

    def matching(self, match_fields: list[str]) -> dict[str, Any]:
        """同义词匹配接口：按字段与全量实体做相似度匹配。

        返回 {"matches": [{field, entity_id, entity_name, tag, score}], "total"}
        """
        if not match_fields:
            return {"matches": [], "total": 0}
        entities = list(self.db.scalars(select(FileExtractionEntity)).all())
        matches: list[dict[str, Any]] = []
        for field in match_fields:
            norm_field = normalize_text(field)
            if not norm_field:
                continue
            best: dict[str, Any] | None = None
            best_score = 0.0
            for e in entities:
                candidates = [e.entity_name, e.tag or ""]
                if e.synonyms:
                    candidates += (e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms))
                for cand in candidates:
                    if not cand:
                        continue
                    score = levenshtein_ratio(norm_field, normalize_text(cand))
                    if score > best_score:
                        best_score = score
                        best = {"field": field, "entity_id": e.entity_id, "entity_name": e.entity_name, "tag": e.tag}
            if best is not None and best_score >= 0.5:
                best["score"] = round(best_score, 4)
                matches.append(best)
        return {"matches": matches, "total": len(matches)}

    # ===================== 实体 CRUD/查询 =====================

    def search_entities(self, keyword: str, knowledge_id: int | None = None, limit: int = 20) -> dict[str, Any]:
        """按关键词搜索实体（名称/标签/同义词模糊匹配）。"""
        stmt = select(FileExtractionEntity)
        if knowledge_id is not None:
            from app.models.file_info import FileInfo
            file_ids = [row[0] for row in self.db.execute(
                select(FileInfo.file_id).where(FileInfo.knowledge_id == knowledge_id)
            ).all()]
            if not file_ids:
                return {"items": [], "total": 0}
            stmt = stmt.where(FileExtractionEntity.file_id.in_(file_ids))
        entities = list(self.db.scalars(stmt.limit(500)).all())
        kw = normalize_text(keyword)
        scored: list[dict[str, Any]] = []
        for e in entities:
            name = normalize_text(e.entity_name)
            tag = normalize_text(e.tag or "")
            syns = e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms or [])
            syn_norm = [normalize_text(s) for s in syns]
            if kw in name or kw in tag or any(kw in s for s in syn_norm):
                score = 1.0 if kw == name else 0.8 if kw in name else 0.5
                item = self._entity_to_dict(e)
                item["score"] = score
                scored.append(item)
        scored.sort(key=lambda x: x["score"], reverse=True)
        items = scored[:limit]
        return {"items": items, "total": len(scored)}

    def list_entities(self, knowledge_id: int | None = None, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        """分页列出实体。"""
        stmt = select(FileExtractionEntity)
        if knowledge_id is not None:
            from app.models.file_info import FileInfo
            file_ids = [row[0] for row in self.db.execute(
                select(FileInfo.file_id).where(FileInfo.knowledge_id == knowledge_id)
            ).all()]
            if not file_ids:
                return {"items": [], "total": 0, "page": page, "page_size": page_size}
            stmt = stmt.where(FileExtractionEntity.file_id.in_(file_ids))
        total = len(list(self.db.scalars(stmt).all()))
        offset = (page - 1) * page_size
        rows = list(self.db.scalars(stmt.order_by(FileExtractionEntity.entity_id).offset(offset).limit(page_size)).all())
        return {"items": [self._entity_to_dict(e) for e in rows], "total": total, "page": page, "page_size": page_size}

    def get_entity(self, entity_id: str) -> dict[str, Any]:
        """实体详情（含属性）。"""
        entity = self.db.get(FileExtractionEntity, entity_id)
        if entity is None:
            raise NotFoundError(f"实体不存在: {entity_id}")
        attrs = list(self.db.scalars(
            select(FileExtractionAttribute).where(FileExtractionAttribute.entity_id == entity_id)
        ).all())
        result = self._entity_to_dict(entity)
        result["attributes"] = [{"name": a.attr_name, "value": a.attr_value, "type": a.attr_type} for a in attrs]
        return result

    def update_entity(self, entity_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """更新实体（entity_name/tag/desc/synonyms/img_url/video_url）。"""
        entity = self.db.get(FileExtractionEntity, entity_id)
        if entity is None:
            raise NotFoundError(f"实体不存在: {entity_id}")
        if "entity_name" in payload and payload["entity_name"]:
            entity.entity_name = payload["entity_name"]
        if "tag" in payload and payload["tag"] is not None:
            entity.tag = payload["tag"]
        if "desc" in payload:
            entity.description = payload["desc"]
        if "synonyms" in payload:
            entity.synonyms = payload["synonyms"] if isinstance(payload["synonyms"], list) else list(payload["synonyms"])
        if "img_url" in payload:
            entity.img_url = payload["img_url"]
        if "video_url" in payload:
            entity.video_url = payload["video_url"]
        self.db.commit()
        self.db.refresh(entity)
        return self._entity_to_dict(entity)

    def delete_entities(self, entity_ids: list[str]) -> dict[str, Any]:
        """批量删除实体（逻辑删：从 DB 移除 + Neo4j 节点删除）。"""
        deleted: list[str] = []
        failed: list[dict[str, Any]] = []
        for entity_id in entity_ids:
            entity = self.db.get(FileExtractionEntity, entity_id)
            if entity is None:
                failed.append({"entity_id": entity_id, "reason": "不存在"})
                continue
            try:
                # Neo4j 删除节点及其关系
                self.client.execute_write(
                    "MATCH (n {entity_id: $entity_id}) DETACH DELETE n",
                    {"entity_id": entity_id},
                )
                self.db.delete(entity)
                deleted.append(entity_id)
            except Exception as exc:  # noqa: BLE001
                failed.append({"entity_id": entity_id, "reason": str(exc)})
        self.db.commit()
        return {"deleted": deleted, "failed": failed, "total": len(entity_ids)}

    def graph_of_entity(self, entity_id: str, depth: int = 2) -> dict[str, Any]:
        """实体的邻接子图（Neo4j K-Hop 遍历）。"""
        entity = self.db.get(FileExtractionEntity, entity_id)
        if entity is None:
            raise NotFoundError(f"实体不存在: {entity_id}")
        cypher = (
            "MATCH (n {entity_id: $entity_id}) "
            f"OPTIONAL MATCH p = (n)-[*1..{depth}]-(m) "
            "WITH collect(DISTINCT m) AS nodes "
            "UNWIND nodes AS node "
            "RETURN DISTINCT node.entity_id AS entity_id, node.name AS name, node.type AS type, node.synonyms AS synonyms"
        )
        rows = self.client.execute_read(cypher, {"entity_id": entity_id})
        entities: list[dict[str, Any]] = [{
            "entity_id": r.get("entity_id") or entity_id,
            "entity_name": r.get("name") or entity.entity_name,
            "tag": r.get("type"),
            "synonyms": r.get("synonyms") or [],
            "type": r.get("type"),
        } for r in rows]
        # 关系
        rel_cypher = (
            "MATCH (n {entity_id: $entity_id})-[r]-(m) "
            "RETURN n.entity_id AS from_id, type(r) AS rel_type, r.rel_type AS rel_name, m.entity_id AS to_id "
            "LIMIT 200"
        )
        rel_rows = self.client.execute_read(rel_cypher, {"entity_id": entity_id})
        relations: list[dict[str, Any]] = [{
            "from": r.get("from_id"),
            "relation": r.get("rel_name") or r.get("rel_type") or "unknown",
            "to": r.get("to_id"),
        } for r in rel_rows]
        return {"entities": entities, "relations": relations}

    def link_entities(self, from_entity_id: str, relation: str, to_entity_id: str) -> dict[str, Any]:
        """实体间建关系（relationship type = 关系名，并保留 rel_type 属性）。"""
        if not from_entity_id or not relation or not to_entity_id:
            raise InvalidParamsError("from_entity_id / relation / to_entity_id 均不能为空")
        safe_type = "`" + str(relation or "REL").replace("`", "") + "`"
        cypher = (
            "MATCH (s {entity_id: $from_id}), (o {entity_id: $to_id}) "
            f"MERGE (s)-[r:{safe_type} {{rel_type: $rel_type}}]->(o) "
            "ON CREATE SET r.relation_id = $relation_id, r.created_at = datetime() "
            "RETURN r.relation_id AS relation_id"
        )
        relation_id = generate_id("rel")
        rows = self.client.execute_write(cypher, {
            "from_id": from_entity_id,
            "to_id": to_entity_id,
            "rel_type": relation,
            "relation_id": relation_id,
        })
        return {"relation_id": rows[0]["relation_id"] if rows else relation_id, "success": True}

    # ===================== 内部实现 =====================

    def _load_dictionary(self, knowledge_id: int | None) -> list[dict[str, Any]]:
        """加载实体词典：DB 实体 + Neo4j 实体（名称/同义词/类型）。"""
        dictionary: list[dict[str, Any]] = []
        stmt = select(FileExtractionEntity)
        if knowledge_id is not None:
            from app.models.file_info import FileInfo
            file_ids = [row[0] for row in self.db.execute(
                select(FileInfo.file_id).where(FileInfo.knowledge_id == knowledge_id)
            ).all()]
            if file_ids:
                stmt = stmt.where(FileExtractionEntity.file_id.in_(file_ids))
        entities = list(self.db.scalars(stmt.limit(2000)).all())
        for e in entities:
            dictionary.append({
                "name": e.entity_name,
                "type": e.tag or "未知",
                "entity_id": e.entity_id,
                "synonyms": e.synonyms if isinstance(e.synonyms, list) else list(e.synonyms or []),
            })
        # Neo4j 补充
        try:
            rows = self.client.execute_read(
                "MATCH (n:KgmsEntity) RETURN n.name AS name, n.type AS type, n.entity_id AS entity_id LIMIT 2000"
            )
            for r in rows:
                name = r.get("name")
                if name and not any(d["name"] == name for d in dictionary):
                    dictionary.append({
                        "name": str(name),
                        "type": str(r.get("type") or "未知"),
                        "entity_id": r.get("entity_id"),
                        "synonyms": [],
                    })
        except Exception as exc:  # noqa: BLE001
            logger.warning("加载 Neo4j 词典失败: %s", exc)
        return dictionary

    def _find_same_name(self, entity_name: str, exclude: str | None = None) -> list[dict[str, Any]]:
        """查找同名候选实体（DB + Neo4j）。"""
        candidates: list[dict[str, Any]] = []
        stmt = select(FileExtractionEntity).where(FileExtractionEntity.entity_name == entity_name)
        if exclude:
            stmt = stmt.where(FileExtractionEntity.entity_id != exclude)
        for e in self.db.scalars(stmt).all():
            candidates.append({"entity_id": e.entity_id, "entity_name": e.entity_name, "tag": e.tag, "source": "db"})
        try:
            rows = self.client.execute_read(
                "MATCH (n:KgmsEntity {name: $name}) RETURN n.entity_id AS entity_id, n.name AS name, n.type AS type LIMIT 20",
                {"name": entity_name},
            )
            for r in rows:
                if r.get("entity_id") == exclude:
                    continue
                candidates.append({
                    "entity_id": r.get("entity_id"),
                    "entity_name": r.get("name"),
                    "tag": r.get("type"),
                    "source": "neo4j",
                })
        except Exception as exc:  # noqa: BLE001
            logger.warning("Neo4j 同名候选查询失败: %s", exc)
        return candidates

    def _build_entity(self, entry: dict[str, Any], confidence: float, matched_in: str) -> dict[str, Any]:
        """构造对齐结果项。"""
        return {
            "name": entry["name"],
            "type": entry.get("type") or "未知",
            "confidence": round(confidence, 2),
            "entity_id": entry.get("entity_id"),
            "synonyms": entry.get("synonyms") or [],
            "matched_in": matched_in,
        }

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
            "review_status": e.review_status,
        }


entity_service: EntityService = EntityService()

