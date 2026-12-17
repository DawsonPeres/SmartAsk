"""审核业务服务：切分/抽取/导入三类审核的通过/驳回与同义词词典回写。"""
from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select

from app.connectors.mysql import SessionLocal
from app.connectors.redis import get_redis
from app.core.constants import FileStatus, ReviewStatus
from app.core.exceptions import FileNotFoundError, InvalidParamsError
from app.core.logging import get_logger
from app.models.extraction import (
    FileExtractionAttribute,
    FileExtractionEntity,
    FileExtractionRelation,
)
from app.models.file_info import FileInfo
from app.models.file_slice import FileSlice

logger: logging.Logger = get_logger("services.review")

# 同义词词典（Redis Hash：entity_name -> JSON 数组），审核通过时回写
_SYNONYM_DICT_KEY = "smartask:synonym:dict"

_VALID_AUDIT_TYPES = ("cut", "extract", "import")


class ReviewService:
    """审核域业务服务。"""

    def approve(
        self,
        file_id: str,
        audit_type: str,
        audit: int,
        reason: str = "",
    ) -> dict[str, Any]:
        """审核通过。

        audit_type: "cut"（切分）/ "extract"（抽取）/ "import"（导入）。
        audit: 1=通过 0=驳回（通过时 audit 应为 1）。
        通过后更新对应记录的 review_status=approved，并回写同义词词典。
        """
        if audit_type not in _VALID_AUDIT_TYPES:
            raise InvalidParamsError(f"非法审核类型: {audit_type}，应为 {_VALID_AUDIT_TYPES}")
        if audit != 1:
            raise InvalidParamsError("approve 仅用于审核通过（audit=1）；驳回请用 reject")
        record = self._get_file(file_id)
        if audit_type == "cut":
            self._approve_cut(file_id, reason)
        elif audit_type == "extract":
            self._approve_extract(file_id, reason)
        else:  # import
            self._update_file_status(file_id, FileStatus.DONE, reason or "导入审核通过")
        self._sync_synonyms(file_id, audit_type)
        return {
            "approved": True,
            "file_id": file_id,
            "audit_type": audit_type,
            "reason": reason,
            "status": record.status,
        }

    def reject(
        self,
        file_id: str,
        audit_type: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """审核驳回：记录 reject_reason，状态置 rejected。"""
        if audit_type not in _VALID_AUDIT_TYPES:
            raise InvalidParamsError(f"非法审核类型: {audit_type}，应为 {_VALID_AUDIT_TYPES}")
        self._get_file(file_id)
        if audit_type == "cut":
            with SessionLocal() as db:
                rows = db.execute(
                    select(FileSlice).where(FileSlice.file_id == file_id),
                ).scalars().all()
                for row in rows:
                    row.review_status = ReviewStatus.REJECTED.value
                    row.reject_reason = reason or "切分审核驳回"
                db.commit()
            self._update_file_status(file_id, FileStatus.FAILED, reason or "切分审核驳回")
        elif audit_type == "extract":
            self._reject_extract(file_id, reason)
        else:  # import
            self._update_file_status(file_id, FileStatus.FAILED, reason or "导入审核驳回")
        return {
            "approved": False,
            "file_id": file_id,
            "audit_type": audit_type,
            "reason": reason,
        }

    # ---- 内部实现 ----

    def _approve_cut(self, file_id: str, reason: str) -> None:
        """切分审核通过：切片状态 approved。"""
        with SessionLocal() as db:
            rows = db.execute(
                select(FileSlice).where(FileSlice.file_id == file_id),
            ).scalars().all()
            if not rows:
                logger.info("切分审核通过但无切片记录: file_id=%s", file_id)
            for row in rows:
                row.review_status = ReviewStatus.APPROVED.value
                if reason:
                    row.reject_reason = None
            db.commit()
        self._update_file_status(file_id, FileStatus.DONE, reason or "切分审核通过")

    def _approve_extract(self, file_id: str, reason: str) -> None:
        """抽取审核通过：实体/属性/关系状态 approved + 入 Neo4j。

        冲突实体（conflict_status=deleted）不入图；merged 关联已有实体。
        """
        with SessionLocal() as db:
            entities = db.execute(
                select(FileExtractionEntity).where(
                    FileExtractionEntity.file_id == file_id,
                    FileExtractionEntity.conflict_status != "deleted",
                ),
            ).scalars().all()
            entity_ids = [e.entity_id for e in entities]
            for e in entities:
                e.review_status = ReviewStatus.APPROVED.value
                if reason:
                    e.reject_reason = None
            if entity_ids:
                attrs = db.execute(
                    select(FileExtractionAttribute).where(
                        FileExtractionAttribute.entity_id.in_(entity_ids),
                    ),
                ).scalars().all()
                for a in attrs:
                    a.review_status = ReviewStatus.APPROVED.value
                    if reason:
                        a.reject_reason = None
            relations = db.execute(
                select(FileExtractionRelation).where(
                    FileExtractionRelation.file_id == file_id,
                ),
            ).scalars().all()
            for r in relations:
                r.review_status = ReviewStatus.APPROVED.value
                if reason:
                    r.reject_reason = None
            db.commit()
        # 入 Neo4j（冲突 deleted 实体由 graph_import_service 内部过滤）
        try:
            from app.services.graph_import_service import GraphImportService
            logger.info("[审核] 文件 %s 抽取审核通过，开始入 Neo4j", file_id)
            GraphImportService().import_by_template(file_id)
            logger.info("[审核] 文件 %s Neo4j 入库完成", file_id)
            # 入 Neo4j 成功后清空 MySQL 抽取数据（后续以 Neo4j 为数据源）
            from app.services.extract_service import ExtractService
            ExtractService()._clear_extraction(file_id)
            logger.info("[审核] 文件 %s MySQL 抽取数据已清空（后续查询 Neo4j）", file_id)
        except Exception as exc:  # noqa: BLE001 - 入库失败不阻断审核状态
            logger.error("[审核] 文件 %s Neo4j 入库失败（保留 MySQL 数据）: %s", file_id, exc)
        # 更新抽取任务状态
        self._update_extract_task_status(file_id, "imported", "抽取审核通过，已入库")

    def _update_extract_task_status(self, file_id: str, status: str, message: str) -> None:
        """更新该文件最新抽取任务状态（审核通过->imported，驳回->rejected）。"""
        try:
            from app.models.file_process_task import FileProcessTask
            with SessionLocal() as db:
                task = db.scalar(
                    select(FileProcessTask)
                    .where(
                        FileProcessTask.file_id == file_id,
                        FileProcessTask.task_type == "extract",
                        FileProcessTask.is_deleted == 0,
                    )
                    .order_by(FileProcessTask.create_at.desc()),
                )
                if task is not None:
                    task.status = status
                    task.stage = "import_done" if status == "imported" else "rejected"
                    task.error_msg = message if status == "rejected" else None
                    db.commit()
                    logger.info("[审核] 抽取任务 %s 状态更新为 %s", task.task_id, status)
        except Exception as exc:  # noqa: BLE001
            logger.warning("更新抽取任务状态失败: file_id=%s error=%s", file_id, exc)

    def _reject_extract(self, file_id: str, reason: str) -> None:
        """抽取审核驳回：实体/属性/关系状态 rejected。"""
        with SessionLocal() as db:
            entities = db.execute(
                select(FileExtractionEntity).where(FileExtractionEntity.file_id == file_id),
            ).scalars().all()
            entity_ids = [e.entity_id for e in entities]
            for e in entities:
                e.review_status = ReviewStatus.REJECTED.value
                e.reject_reason = reason or "抽取审核驳回"
            if entity_ids:
                attrs = db.execute(
                    select(FileExtractionAttribute).where(
                        FileExtractionAttribute.entity_id.in_(entity_ids),
                    ),
                ).scalars().all()
                for a in attrs:
                    a.review_status = ReviewStatus.REJECTED.value
                    a.reject_reason = reason or "抽取审核驳回"
            relations = db.execute(
                select(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id),
            ).scalars().all()
            for r in relations:
                r.review_status = ReviewStatus.REJECTED.value
                r.reject_reason = reason or "抽取审核驳回"
            db.commit()
        self._update_file_status(file_id, FileStatus.FAILED, reason or "抽取审核驳回")
        self._update_extract_task_status(file_id, "rejected", reason or "抽取审核驳回")

    def _sync_synonyms(self, file_id: str, audit_type: str) -> None:
        """审核通过后回写同义词词典（Redis Hash）。

        从该文件已审核通过的实体抽取 entity_name + synonyms，
        写入 smartask:synonym:dict。Redis 不可用时仅记日志。
        """
        del audit_type
        redis = get_redis()
        if redis is None:
            logger.info("Redis 不可用，跳过同义词词典回写: file_id=%s", file_id)
            return
        try:
            with SessionLocal() as db:
                rows = db.execute(
                    select(FileExtractionEntity).where(
                        FileExtractionEntity.file_id == file_id,
                        FileExtractionEntity.review_status == ReviewStatus.APPROVED.value,
                    ),
                ).scalars().all()
            if not rows:
                return
            for row in rows:
                synonyms = [row.entity_name] + list(row.synonyms or [])
                synonyms = [s for s in synonyms if s]
                redis.hset(
                    _SYNONYM_DICT_KEY,
                    row.entity_name,
                    json.dumps(synonyms, ensure_ascii=False),
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("同义词词典回写失败（忽略）: %s", exc)

    def _get_file(self, file_id: str) -> FileInfo:
        """按 ID 获取文件记录。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            return record

    def _update_file_status(
        self,
        file_id: str,
        status: FileStatus,
        reason: str | None = None,
    ) -> None:
        """更新文件状态。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None:
                return
            record.status = status.value
            if reason is not None:
                record.reason = reason
            db.commit()
