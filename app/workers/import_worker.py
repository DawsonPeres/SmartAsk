"""入图异步任务。"""
from __future__ import annotations

from app.core.logging import get_logger
from app.services.file_service import FileService
from app.services.graph_import_service import GraphImportService
from app.services.task_service import TaskService

logger = get_logger("worker.import")


class ImportWorker:
    """入图任务：file_id → 去重冲突校验 → Schema 校验 → 写 Neo4j。"""

    def __init__(self) -> None:
        self.graph_import_service = GraphImportService()
        self.file_service = FileService()
        self.task_service = TaskService()

    def run(self, file_id: str, config: dict | None = None, task_id: str | None = None) -> dict:
        """执行入图任务。"""
        logger.info("入图任务开始: file_id=%s", file_id)
        try:
            self.file_service.update_status(file_id, "importing", None)
            result = self.graph_import_service.import_by_config(file_id, config or {})
            if task_id:
                self.task_service.checkpoint(task_id, "import_done")
            logger.info("入图完成: file_id=%s", file_id)
            return {"status": "done", "file_id": file_id, **result}
        except Exception as exc:  # noqa: BLE001
            logger.error("入图失败: file_id=%s error=%s", file_id, exc)
            self.file_service.update_status(file_id, "failed", str(exc))
            return {"status": "failed", "file_id": file_id, "error": str(exc)}