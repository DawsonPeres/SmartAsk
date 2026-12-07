"MinerU 连接层：文档解析客户端（httpx），适配 MinerU API 3.4.5 真实接口。"

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import SmartAskError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.mineru")

_POLL_INTERVAL_SECONDS: float = 2.0
_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class MineruClient:
    """MinerU 文档解析客户端（懒加载单例）。"""

    def __init__(self) -> None:
        self._timeout: float = float(settings.mineru_timeout)
        self._backend: str = settings.mineru_backend
        self._effort: str = settings.mineru_effort

    def parse_document(self, file_path: str) -> dict[str, Any]:
        """解析文档，返回统一结构 {pages: [...], markdown}。"""
        size_mb = Path(file_path).stat().st_size / (1024 * 1024)
        if size_mb > 20:
            return self._parse_async(file_path)
        return self._parse_local(file_path)

    def _build_form(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        """构造 MinerU 通用表单参数。"""
        form: dict[str, str] = {
            "return_md": "true",
            "backend": self._backend,
            "effort": self._effort,
        }
        if extra:
            form.update(extra)
        return form

    def _build_files(self, file_path: str) -> list[tuple[str, Any, str]]:
        """构造 multipart files（字段名 files 数组）。"""
        ext = Path(file_path).suffix.lower()
        mime = _MIME_BY_EXT.get(ext, "application/octet-stream")
        return [("files", (Path(file_path).name, open(file_path, "rb"), mime))]

    def _parse_local(self, file_path: str) -> dict[str, Any]:
        """调用 MinerU file_parse 同步接口解析文档。"""
        url = settings.mineru_base_url.rstrip("/") + "/file_parse"
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, files=self._build_files(file_path), data=self._build_form())
                resp.raise_for_status()
            raw: dict[str, Any] = resp.json()
            return self._normalize_result(raw)
        except SmartAskError:
            raise
        except Exception as exc:
            logger.error("MinerU file_parse 解析失败: %s", exc)
            raise SmartAskError(detail=f"MinerU 文档解析失败: {exc}") from exc

    def _parse_async(self, file_path: str) -> dict[str, Any]:
        """调用 MinerU tasks 异步接口：提交 → 轮询 → 取结果。"""
        base_url = settings.mineru_base_url.rstrip("/")
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(base_url + "/tasks", files=self._build_files(file_path), data=self._build_form())
                resp.raise_for_status()
                task_id: str = resp.json().get("task_id") or ""
                if not task_id:
                    raise SmartAskError(detail="MinerU 创建异步任务失败: 无 task_id")
                deadline = time.monotonic() + self._timeout
                while time.monotonic() < deadline:
                    resp = client.get(base_url + "/tasks/" + task_id)
                    resp.raise_for_status()
                    status: str = resp.json().get("status") or ""
                    if status == "completed":
                        break
                    if status == "failed":
                        raise SmartAskError(detail=f"MinerU 异步解析任务失败: {task_id}")
                    time.sleep(_POLL_INTERVAL_SECONDS)
                else:
                    raise SmartAskError(detail="MinerU 异步解析超时")
                resp = client.get(base_url + "/tasks/" + task_id + "/result")
                resp.raise_for_status()
            return self._normalize_result(resp.json())
        except SmartAskError:
            raise
        except Exception as exc:
            logger.error("MinerU tasks 异步解析失败: %s", exc)
            raise SmartAskError(detail=f"MinerU 文档解析失败: {exc}") from exc

    def _normalize_result(self, raw: dict[str, Any]) -> dict[str, Any]:
        """将 MinerU 真实返回归一为统一结构 {pages: [...], markdown}。

        真实返回：{task_id, status, file_names, results: {文件名: {md_content}}}
        提取 results 中首个文件的 md_content 作为 markdown。
        """
        results = raw.get("results") or {}
        markdown: str = ""
        for _name, result in results.items():
            if isinstance(result, dict):
                md = result.get("md_content") or ""
                if md:
                    markdown = md
                    break
        pages: list[dict[str, Any]] = []
        return {"pages": pages, "markdown": markdown}


mineru_client: MineruClient = MineruClient()