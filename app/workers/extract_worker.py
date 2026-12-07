"""抽取异步任务。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.services.extract_service import ExtractService
from app.services.file_service import FileService
from app.services.task_service import TaskService

logger = get_logger("worker.extract")


class ExtractWorker:
    """抽取任务：file_id → LLM 三元组抽取 → 状态流转。"""

    def __init__(self) -> None:
        self.extract_service = ExtractService()
        self.file_service = FileService()
        self.task_service = TaskService()

    def run(self, file_id: str, task_id: str | None = None) -> dict:
        """执行抽取任务。"""
        logger.info("抽取任务开始: file_id=%s", file_id)
        try:
            self.file_service.update_status(file_id, "extracting", None)
            result = self.extract_service.extract(file_id)
            if task_id:
                self.task_service.checkpoint(task_id, "extract_done")
            logger.info(
                "抽取完成: file_id=%s entities=%d relations=%d concepts=%d",
                file_id,
                len(result.get("entities", [])),
                len(result.get("relations", [])),
                len(result.get("concepts", [])),
            )
            return {"status": "done", "file_id": file_id, **result}
        except Exception as exc:  # noqa: BLE001
            logger.error("抽取失败: file_id=%s error=%s", file_id, exc)
            self.file_service.update_status(file_id, "failed", str(exc))
            return {"status": "failed", "file_id": file_id, "error": str(exc)}