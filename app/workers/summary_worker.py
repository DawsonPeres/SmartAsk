"""会话摘要压缩异步任务。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.services.conversation_service import ConversationService

logger = get_logger("worker.summary")


class SummaryWorker:
    """会话摘要任务：conversation_id → LLM 摘要压缩 → summary_status 流转。"""

    def __init__(self) -> None:
        self.conversation_service = ConversationService()

    def run(self, conversation_id: str) -> dict:
        """执行摘要压缩任务。"""
        logger.info("摘要任务开始: conversation_id=%s", conversation_id)
        try:
            result = self.conversation_service.summarize(conversation_id)
            logger.info("摘要完成: conversation_id=%s", conversation_id)
            return {"status": "done", "conversation_id": conversation_id, **result}
        except Exception as exc:  # noqa: BLE001
            logger.error("摘要失败: conversation_id=%s error=%s", conversation_id, exc)
            return {"status": "failed", "conversation_id": conversation_id, "error": str(exc)}