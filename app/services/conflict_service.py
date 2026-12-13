"""实体冲突检测与裁决服务。

冲突判断标准：抽取实体与 Neo4j 已有实体使用「消歧项 + 实体名称」区分——
当 Neo4j 已存在 disambiguation 相同且 name 相同的实体时，判定为冲突。
用户可在前端裁决：融合（merge 到已有实体）/ 删除（deleted，丢弃当前抽取实体）。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, update

from app.connectors.mysql import SessionLocal
from app.connectors.neo4j import neo4j_client
from app.core.exceptions import InvalidParamsError, NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.extraction import FileExtractionEntity
from app.models.file_process_task import FileProcessTask

logger = get_logger("services.conflict")


class ConflictService:
    """抽取实体冲突检测与裁决。"""

    def detect_conflicts(self, file_id: str, disambiguation: str | None = None) -> int:
        """检测抽取实体与 Neo4j 已有实体的冲突（消歧项+名称）。

        对每个抽取实体，若 Neo4j 存在 disambiguation 相同且 name 相同的实体，
        标记 conflict_status=conflict + conflict_with=已有实体名。
        返回冲突实体数量。
        """
        file_id = str(file_id or "").strip()
        disambiguation = str(disambiguation or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")

        # 查 Neo4j 已有实体（消歧项+名称）
        existing = self._load_existing_entities(disambiguation)

        conflict_count = 0
        with SessionLocal() as db:
            rows = db.execute(
                select(FileExtractionEntity).where(
                    FileExtractionEntity.file_id == file_id,
                    FileExtractionEntity.conflict_status != "deleted",
                ),
            ).scalars().all()
            for row in rows:
                name = str(row.entity_name or "").strip()
                key = (disambiguation, name)
                if not name or key not in existing:
                    continue
                # 冲突：Neo4j 已存在同名同消歧项实体
                row.conflict_status = "conflict"
                row.conflict_with = existing[key]
                conflict_count += 1
            db.commit()
        logger.info("[冲突] 文件 %s 检测完成，冲突实体 %d 个（消歧项 %s）", file_id, conflict_count, disambiguation or "-")
        return conflict_count

    def _load_existing_entities(self, disambiguation: str) -> dict[tuple[str, str], str]:
        """从 Neo4j 加载已有实体：{(disambiguation, name): entity_id}。"""
        result: dict[tuple[str, str], str] = {}
        try:
            cypher = (
                "MATCH (n:KgmsEntity) "
                "WHERE n.name IS NOT NULL "
                "RETURN n.disambiguation AS dis, n.name AS name, n.entity_id AS eid"
            )
            if disambiguation:
                cypher = (
                    "MATCH (n:KgmsEntity) "
                    "WHERE n.disambiguation = $disambiguation AND n.name IS NOT NULL "
                    "RETURN n.disambiguation AS dis, n.name AS name, n.entity_id AS eid"
                )
            rows = neo4j_client.execute_read(cypher, {"disambiguation": disambiguation} if disambiguation else {})
            for r in rows:
                name = str(r.get("name") or "").strip()
                dis = str(r.get("dis") or "").strip()
                eid = str(r.get("eid") or "")
                if name:
                    result[(dis, name)] = eid or name
        except Exception as exc:  # noqa: BLE001 - Neo4j 不可用时冲突检测降级为无冲突
            logger.warning("Neo4j 查询失败（冲突检测降级为空）: %s", exc)
        return result

    def list_conflicts(self, file_id: str) -> list[dict[str, Any]]:
        """返回文件的冲突实体列表（conflict_status=conflict）。"""
        file_id = str(file_id or "").strip()
        with SessionLocal() as db:
            rows = db.execute(
                select(FileExtractionEntity).where(
                    FileExtractionEntity.file_id == file_id,
                    FileExtractionEntity.conflict_status == "conflict",
                ),
            ).scalars().all()
            return [
                {
                    "entity_id": r.entity_id,
                    "entity_name": r.entity_name,
                    "disambiguation": r.disambiguation,
                    "conflict_with": r.conflict_with,
                    "tag": r.tag,
                }
                for r in rows
            ]

    def resolve_conflict(self, entity_id: str, action: str) -> dict[str, Any]:
        """裁决冲突实体。

        action=merge：标记 merged（融合到已有实体，审核入库时跳过新建，关联已有实体）；
        action=delete：逻辑删除当前抽取的冲突实体（conflict_status=deleted）。
        """
        entity_id = str(entity_id or "").strip()
        action = str(action or "").strip().lower()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        if action not in ("merge", "delete"):
            raise InvalidParamsError("action 只能为 merge/delete")
        with SessionLocal() as db:
            row = db.get(FileExtractionEntity, entity_id)
            if row is None:
                raise NotFoundError(f"实体不存在: {entity_id}")
            if action == "merge":
                row.conflict_status = "merged"
                logger.info("[冲突] 实体 %s 裁决：融合到已有实体 %s", entity_id, row.conflict_with)
            else:
                row.conflict_status = "deleted"
                logger.info("[冲突] 实体 %s 裁决：删除（冲突已有 %s）", entity_id, row.conflict_with)
            db.commit()
            return {
                "entity_id": entity_id,
                "action": action,
                "conflict_status": row.conflict_status,
            }

    def clear_conflicts(self, file_id: str) -> int:
        """清除文件的冲突标记（重新检测前调用）。"""
        with SessionLocal() as db:
            db.execute(
                update(FileExtractionEntity)
                .where(FileExtractionEntity.file_id == file_id)
                .values(conflict_status="none", conflict_with=None),
            )
            db.commit()
        return 0


# 兼容旧引用
conflict_service: ConflictService = ConflictService()
