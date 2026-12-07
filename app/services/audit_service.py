"""操作审计服务：审计日志写入与查询。"""
from __future__ import annotations

import json
from typing import Any

from app.connectors.mysql import SessionLocal
from app.core.logging import get_logger
from app.models.audit_log import AuditLog

logger = get_logger("services.audit")


class AuditService:
    """操作审计服务。"""

    def log(
        self,
        user_id: int | None,
        conversation_id: str | None,
        action: str,
        detail: Any = None,
    ) -> int:
        """写入一条审计日志，返回日志 id。detail 非字符串时序列化为 JSON。"""
        detail_str: str | None
        if detail is None:
            detail_str = None
        elif isinstance(detail, str):
            detail_str = detail
        else:
            detail_str = json.dumps(detail, ensure_ascii=False)
        with SessionLocal() as db:
            entry = AuditLog(
                user_id=user_id,
                conversation_id=conversation_id,
                action=action,
                detail=detail_str,
            )
            db.add(entry)
            db.commit()
            db.refresh(entry)
            return entry.id

    def query(
        self,
        user_id: int | None = None,
        action: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """按用户/动作分页查询审计日志，返回 {items, total, page, page_size}。"""
        with SessionLocal() as db:
            q = db.query(AuditLog)
            if user_id is not None:
                q = q.filter(AuditLog.user_id == user_id)
            if action:
                q = q.filter(AuditLog.action == action)
            total = q.count()
            rows = (
                q.order_by(AuditLog.create_time.desc())
                .offset(max(0, page - 1) * page_size)
                .limit(page_size)
                .all()
            )
        return {
            "items": [self._to_dict(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def _to_dict(self, entry: AuditLog) -> dict[str, Any]:
        return {
            "id": entry.id,
            "user_id": entry.user_id,
            "conversation_id": entry.conversation_id,
            "action": entry.action,
            "detail": entry.detail,
            "ip": entry.ip,
            "create_time": entry.create_time,
        }