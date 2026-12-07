"""文档解析异步任务。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.services.file_service import FileService
from app.services.parse_service import ParseService
from app.services.task_service import TaskService

logger = get_logger("worker.parse")


class ParseWorker:
    """文档解析任务：file_id → MinerU 解析 → 状态流转。"""

    def __init__(self) -> None:
        self.file_service = FileService()
        self.parse_service = ParseService()
        self.task_service = TaskService()

    def run(self, file_id: str, task_id: str | None = None) -> dict:
        """执行解析任务。"""
        logger.info("解析任务开始: file_id=%s", file_id)
        try:
            self.file_service.update_status(file_id, "slicing", None)
            result = self.parse_service.parse_document(file_id)
            if task_id:
                self.task_service.checkpoint(task_id, "parse_done")
            logger.info("解析完成: file_id=%s pages=%d", file_id, len(result.get("pages", [])))
            return {"status": "done", "file_id": file_id, "pages": len(result.get("pages", []))}
        except Exception as exc:  # noqa: BLE001
            logger.error("解析失败: file_id=%s error=%s", file_id, exc)
            self.file_service.update_status(file_id, "failed", str(exc))
            return {"status": "failed", "file_id": file_id, "error": str(exc)}