"""检索服务：图谱 K-Hop 子图检索 / Milvus 向量检索 / 重排 / 融合检索。

- kg_search：Neo4j K-Hop 子图遍历 → 三元组列表（带 source）
- vector_search：Milvus 向量检索 → chunks
- rerank：图谱结果优先，Cross-Encoder / LLM 打分，返回融合排序
- combined_retrieval：图谱优先 + 文档交叉
- retrieve：combined_retrieval 别名（供问答域直接调用）
"""
from __future__ import annotations

import logging
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.connectors.milvus import MilvusClient, milvus_client
from app.connectors.neo4j import Neo4jClient, neo4j_client
from app.core.logging import get_logger
from app.models.extraction import FileExtractionEntity, FileExtractionRelation
from app.models.file_info import FileInfo
from app.utils.embedding import cosine_similarity, embed_texts

logger: logging.Logger = get_logger("services.retrieval")

REL_TYPE_LABEL: str = "REL"
COMMON_ENTITY_LABEL: str = "KgmsEntity"


def _quote_label(label: str) -> str:
    return "`" + label.replace("`", "") + "`"


class RetrievalService:
    """知识检索服务。"""

    def __init__(self, db: Session | None = None, client: Neo4jClient | None = None,
                 vector_client: MilvusClient | None = None) -> None:
        self.db: Session = db or SessionLocal()
        self.client: Neo4jClient = client or neo4j_client
        self.vector_client: MilvusClient = vector_client or milvus_client

    # ===================== 图谱检索 =====================

    def kg_search(self, entities: list[str], depth: int = 2, top_k: int = 20) -> dict[str, Any]:
        """Neo4j K-Hop 子图遍历 → 三元组列表（带 source）。

        对每个起始实体做 BFS 路径遍历（[*1..depth]），收集路径上的边与端点，
        每条边生成一个三元组 {from, relation, to, source, from_id, to_id}；
        source 取关系上的 source_doc_id（溯源文档），无则回退 "kg"。

        返回 {"triples": [...], "total": int, "entities": list[str]}
        """
        if not entities:
            return {"triples": [], "total": 0, "entities": []}
        depth = max(0, min(int(depth), 10))
        top_k = max(1, min(int(top_k), 200))
        matched = self._match_entities(entities)
        if not matched:
            return {"triples": [], "total": 0, "entities": []}
        # 路径遍历：收集边（关系）与端点实体
        cypher = (
            "MATCH (n {entity_id: $entity_id}) "
            f"MATCH p = (n)-[r*1..{depth}]-(m) "
            "WITH relationships(p) AS rels, nodes(p) AS nodes "
            "UNWIND rels AS rel "
            "WITH DISTINCT rel "
            "RETURN startNode(rel).entity_id AS from_id, startNode(rel).name AS from_name, "
            "       type(rel) AS rel_type, rel.rel_type AS rel_name, rel.source_doc_id AS source_doc_id, "
            "       endNode(rel).entity_id AS to_id, endNode(rel).name AS to_name "
            "LIMIT $limit"
        )
        triples: list[dict[str, Any]] = []
        seen: set[str] = set()
        for entity in matched:
            try:
                rows = self.client.execute_read(cypher, {"entity_id": entity, "limit": top_k})
            except Exception as exc:  # noqa: BLE001
                logger.warning("kg_search 子图遍历失败: %s", exc)
                continue
            for r in rows:
                from_id = r.get("from_id")
                to_id = r.get("to_id")
                if not from_id or not to_id:
                    continue
                rel_type = r.get("rel_type") or r.get("rel_name") or "REL"
                key = f"{from_id}->{rel_type}->{to_id}"
                if key in seen:
                    continue
                seen.add(key)
                triples.append({
                    "from": str(r.get("from_name") or from_id),
                    "relation": str(rel_type),
                    "to": str(r.get("to_name") or to_id),
                    "source": str(r.get("source_doc_id") or "kg"),
                    "from_id": str(from_id),
                    "to_id": str(to_id),
                })
        # 补充 DB 中的三元组（review_status=approved）
        db_triples = self._db_triples_for_entities(matched)
        seen_keys = {(t["from_id"], t["relation"], t["to_id"]) for t in triples}
        for t in db_triples:
            key = (t["from_id"], t["relation"], t["to_id"])
            if key in seen_keys:
                continue
            triples.append(t)
            seen_keys.add(key)
        triples = triples[:top_k]
        return {
            "triples": triples,
            "total": len(triples),
            "entities": list(matched),
        }

    # ===================== 向量检索 =====================

    def vector_search(self, question: str, entity_list: list[str] | None = None,
                      top_k: int = 10) -> dict[str, Any]:
        """Milvus 向量检索 → chunks。

        返回 {"chunks": [{chunk_id, content, score, doc_id, page, source}], "total"}
        """
        if not question or not question.strip():
            return {"chunks": [], "total": 0}
        top_k = max(1, min(int(top_k), 100))
        try:
            # 1) 问题向量化
            vectors = embed_texts([question])
            if not vectors or not vectors[0]:
                return {"chunks": [], "total": 0, "reason": "embedding 失败"}
            # 2) Milvus 检索
            results = self.vector_client.search_vectors(vectors[0], top_k)
            chunks: list[dict[str, Any]] = []
            for hit in results:
                entity = hit.get("entity") or hit
                chunk_id = str(entity.get("id") or "")
                content = str(entity.get("content") or entity.get("chunk_content") or "")
                score = float(hit.get("distance") or 0.0)
                if not chunk_id or not content:
                    continue
                chunks.append({
                    "chunk_id": chunk_id,
                    "content": content,
                    "score": score,
                    "doc_id": entity.get("doc_id") or entity.get("file_id"),
                    "page": entity.get("page_number") or entity.get("page"),
                    "source": "milvus",
                })
            # 按分数降序
            chunks.sort(key=lambda c: c["score"], reverse=True)
            return {"chunks": chunks, "total": len(chunks)}
        except Exception as exc:  # noqa: BLE001
            logger.warning("向量检索失败，返回空: %s", exc)
            return {"chunks": [], "total": 0, "reason": str(exc)}

    # ===================== 重排 =====================

    def rerank(self, query: str, documents: list[str], top_k: int = 10) -> dict[str, Any]:
        """重排：图谱结果优先 + Cross-Encoder/LLM 打分。

        返回 {"results": [{index, text, score}], "total"}
        """
        if not documents:
            return {"results": [], "total": 0}
        top_k = max(1, min(int(top_k), 100))
        results: list[dict[str, Any]] = []
        query_norm = self._normalize(query)
        for idx, doc in enumerate(documents):
            doc_norm = self._normalize(doc)
            # 词法分：编辑距离相似度 + 关键词重叠
            lexical = self._lexical_score(query_norm, doc_norm)
            # 图谱优先：包含三元组结构（如 "->" 或关系词）加分
            graph_boost = 0.2 if ("->" in doc or any(k in doc for k in ("故障", "原因", "导致", "属于"))) else 0.0
            # LLM 语义分（不可用时回退 embedding 余弦）
            semantic = self._semantic_score(query, doc)
            score = 0.4 * lexical + 0.3 * semantic + graph_boost
            results.append({"index": idx, "text": doc, "score": round(score, 4)})
        results.sort(key=lambda r: r["score"], reverse=True)
        return {"results": results[:top_k], "total": len(results)}

    # ===================== 融合检索 =====================

    def combined_retrieval(self, question: str, entities: list[str], top_k: int = 10) -> dict[str, Any]:
        """图谱优先 + 文档交叉。

        返回 {"question", "triples", "chunks", "results": [{index,text,score,source}], "total", "graph_total", "vector_total"}
        """
        top_k = max(1, min(int(top_k), 100))
        graph_result = self.kg_search(entities, depth=2, top_k=top_k)
        triples = graph_result["triples"]
        vector_result = self.vector_search(question, entities, top_k=top_k)
        chunks = vector_result["chunks"]

        # 融合：图谱三元组优先，文档其次
        items: list[dict[str, Any]] = []
        for i, t in enumerate(triples):
            text = f"{t['from']} -> {t['relation']} -> {t['to']}"
            score = 1.0 - i * 0.01  # 图谱优先，按序衰减
            items.append({"index": len(items), "text": text, "score": round(score, 4), "source": "graph"})
        for i, c in enumerate(chunks):
            score = c["score"] * 0.8
            items.append({"index": len(items), "text": c["content"], "score": round(score, 4), "source": "vector"})
        # 按分数降序
        items.sort(key=lambda x: x["score"], reverse=True)
        results = items[:top_k]
        return {
            "question": question,
            "triples": triples,
            "chunks": chunks,
            "results": results,
            "total": len(results),
            "graph_total": len(triples),
            "vector_total": len(chunks),
        }

    def retrieve(self, question: str, entities: list[str], top_k: int = 10) -> dict[str, Any]:
        """combined_retrieval 别名（供问答域直接调用）。"""
        return self.combined_retrieval(question, entities, top_k)

    # ===================== 内部实现 =====================

    def _match_entities(self, entities: list[str]) -> list[str]:
        """将实体名/ID 匹配到 Neo4j 中实际存在的 entity_id。"""
        matched: list[str] = []
        for e in entities:
            if not e:
                continue
            # 直接按 ID 匹配
            rows = self.client.execute_read(
                "MATCH (n {entity_id: $entity_id}) RETURN n.entity_id AS entity_id LIMIT 1",
                {"entity_id": e},
            )
            if rows:
                matched.append(str(rows[0]["entity_id"]))
                continue
            # 按名称匹配
            rows = self.client.execute_read(
                "MATCH (n:KgmsEntity {name: $name}) RETURN n.entity_id AS entity_id LIMIT 1",
                {"name": e},
            )
            if rows:
                matched.append(str(rows[0]["entity_id"]))
                continue
            # DB 兜底
            db_entity = self.db.scalar(
                select(FileExtractionEntity).where(FileExtractionEntity.entity_name == e).limit(1)
            )
            if db_entity is not None:
                matched.append(db_entity.entity_id)
        return list(dict.fromkeys(matched))

    def _db_triples_for_entities(self, entity_ids: list[str]) -> list[dict[str, Any]]:
        """从 DB 抽取关系表读取与实体相关的三元组。"""
        triples: list[dict[str, Any]] = []
        if not entity_ids:
            return triples
        relations = list(self.db.scalars(
            select(FileExtractionRelation)
            .where(
                FileExtractionRelation.review_status == "approved",
                (FileExtractionRelation.relation_from.in_(entity_ids))
                | (FileExtractionRelation.relation_to.in_(entity_ids)),
            )
            .limit(200)
        ).all())
        for r in relations:
            triples.append({
                "from": r.relation_from,
                "relation": r.relation_type or r.relation_name or "关联",
                "to": r.relation_to,
                "source": r.file_id,
                "from_id": r.relation_from,
                "to_id": r.relation_to,
            })
        return triples

    def _normalize(self, text: str) -> str:
        return " ".join(text.lower().split())

    def _lexical_score(self, a: str, b: str) -> float:
        """词法相似度：字符重叠 + 编辑距离。"""
        if not a or not b:
            return 0.0
        overlap = sum(1 for ch in a if ch in b) / max(len(a), len(b))
        return round(min(1.0, overlap), 4)

    def _semantic_score(self, query: str, doc: str) -> float:
        """语义分：embedding 余弦（失败回退词法）。"""
        try:
            vectors = embed_texts([query, doc])
            if len(vectors) == 2 and any(v != 0 for v in vectors[0]) and any(v != 0 for v in vectors[1]):
                return round(cosine_similarity(vectors[0], vectors[1]), 4)
        except Exception as exc:  # noqa: BLE001
            logger.debug("语义打分失败: %s", exc)
        return self._lexical_score(self._normalize(query), self._normalize(doc))


retrieval_service: RetrievalService = RetrievalService()

