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
        """抽取审核通过：实体/属性/关系状态 approved。"""
        with SessionLocal() as db:
            entities = db.execute(
                select(FileExtractionEntity).where(FileExtractionEntity.file_id == file_id),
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
                select(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id),
            ).scalars().all()
            for r in relations:
                r.review_status = ReviewStatus.APPROVED.value
                if reason:
                    r.reject_reason = None
            db.commit()
        self._update_file_status(file_id, FileStatus.EXTRACTING, reason or "抽取审核通过")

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
