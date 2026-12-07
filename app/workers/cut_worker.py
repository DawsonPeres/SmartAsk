"""切分异步任务。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.services.cut_service import CutService
from app.services.file_service import FileService
from app.services.task_service import TaskService

logger = get_logger("worker.cut")


class CutWorker:
    """切分任务：file_id → 标题切分 → 状态流转。"""

    def __init__(self) -> None:
        self.cut_service = CutService()
        self.file_service = FileService()
        self.task_service = TaskService()

    def run(self, file_id: str, task_id: str | None = None) -> dict:
        """执行切分任务。"""
        logger.info("切分任务开始: file_id=%s", file_id)
        try:
            slices = self.cut_service.split(file_id)
            if task_id:
                self.task_service.checkpoint(task_id, "cut_done")
            logger.info("切分完成: file_id=%s slices=%d", file_id, len(slices))
            return {"status": "done", "file_id": file_id, "slices": len(slices)}
        except Exception as exc:  # noqa: BLE001
            logger.error("切分失败: file_id=%s error=%s", file_id, exc)
            self.file_service.update_status(file_id, "failed", str(exc))
            return {"status": "failed", "file_id": file_id, "error": str(exc)}