"""业务服务层统一出口。"""
from __future__ import annotations

from app.services.answer_service import AnswerService
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.conversation_service import ConversationService
from app.services.intent_service import IntentService
from app.services.qa_workflow import QaWorkflow

# RetrievalService 依赖 neo4j/milvus 可选包；环境缺失时由 qa_workflow 懒加载兜底
try:
    from app.services.retrieval_service import RetrievalService
except Exception:  # noqa: BLE001
    RetrievalService = None  # type: ignore[assignment]

__all__ = [
    "AnswerService",
    "AuditService",
    "AuthService",
    "ConversationService",
    "IntentService",
    "QaWorkflow",
    # RetrievalService 依环境可用性可选导出
    # "RetrievalService",
]