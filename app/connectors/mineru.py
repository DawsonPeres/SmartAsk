"""MinerU 连接层：文档解析客户端（httpx）。

支持两种模式（settings.mineru_mode）：
- official（默认）：MinerU 官方免费 API（https://mineru.net/apiManage/docs）
  流程：file-urls/batch 申请签名上传URL -> PUT 上传本地文件（系统自动提交解析）
  -> 轮询 /api/v4/extract/task/{task_id} -> 下载 ZIP -> 提取 full.md
- local：自建 MinerU 服务（file_parse / tasks 接口，已废弃保留兼容）
"""

from __future__ import annotations

import io
import logging
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import SmartAskError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.mineru")

_POLL_INTERVAL_SECONDS: float = 3.0
_POLL_TIMEOUT_SECONDS: float = 1800.0  # 官方 API 最长为 30 分钟
_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class MineruClient:
    """MinerU 文档解析客户端（懒加载单例）。"""

    def __init__(self) -> None:
        self._timeout: float = float(settings.mineru_timeout)
        self._mode: str = str(settings.mineru_mode or "official").strip().lower()
        self._model_version: str = str(settings.mineru_model_version or "vlm").strip()
        self._base_url: str = str(settings.mineru_base_url or "https://mineru.net").rstrip("/")
        self._backend: str = settings.mineru_backend
        self._effort: str = settings.mineru_effort

    def parse_document(self, file_path: str) -> dict[str, Any]:
        """解析文档，返回统一结构 {pages: [...], markdown}。"""
        if self._mode == "official":
            return self._parse_official(file_path)
        # local 模式（兼容）
        size_mb = Path(file_path).stat().st_size / (1024 * 1024)
        if size_mb > 20:
            return self._parse_async(file_path)
        return self._parse_local(file_path)

    # ===================== 官方 API 模式 =====================

    def _headers(self) -> dict[str, str]:
        """官方 API 鉴权头。"""
        token = str(settings.mineru_api_key or "").strip()
        if not token:
            raise SmartAskError(detail="MinerU 官方 API 未配置 Token（MINERU_API_KEY）")
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _parse_official(self, file_path: str) -> dict[str, Any]:
        """官方精准解析 API：申请上传URL -> 上传 -> 轮询 -> 下载ZIP提取markdown。"""
        file_path = str(file_path or "")
        if not Path(file_path).exists():
            raise SmartAskError(detail=f"文件不存在: {file_path}")
        name = Path(file_path).name
        try:
            with httpx.Client(timeout=self._timeout) as client:
                # 1) 申请签名上传 URL
                logger.info("[MinerU官方] 申请上传 URL: %s", name)
                resp = client.post(
                    self._base_url + "/api/v4/file-urls/batch",
                    headers=self._headers(),
                    json={
                        "files": [{"name": name}],
                        "model_version": self._model_version,
                        "enable_formula": True,
                        "enable_table": True,
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                if body.get("code") != 0:
                    raise SmartAskError(detail=f"MinerU 申请上传URL失败: {body.get('msg') or body}")
                data = body.get("data") or {}
                batch_id = data.get("batch_id") or ""
                urls = data.get("file_urls") or []
                if not urls:
                    raise SmartAskError(detail="MinerU 申请上传URL返回为空")
                upload_url = urls[0]

                # 2) PUT 上传文件（官方要求不设 Content-Type）
                logger.info("[MinerU官方] 上传文件: %s", name)
                with open(file_path, "rb") as f:
                    up = client.put(upload_url, content=f.read())
                up.raise_for_status()

                # 3) 轮询批量结果（GET /api/v4/extract-results/batch/{batch_id}）
                logger.info("[MinerU官方] 轮询解析结果: batch=%s", batch_id)
                full_zip_url = self._poll_batch_result(client, batch_id, name)
                # 4) 下载 ZIP 提取 markdown
                logger.info("[MinerU官方] 下载解析结果: %s", full_zip_url)
                zresp = client.get(full_zip_url)
                zresp.raise_for_status()
                markdown = self._extract_md_from_zip(zresp.content)
                logger.info("[MinerU官方] 解析完成，markdown 长度 %d", len(markdown))
                return {"pages": [], "markdown": markdown}
        except SmartAskError:
            raise
        except Exception as exc:
            logger.error("[MinerU官方] 解析失败: %s", exc)
            raise SmartAskError(detail=f"MinerU 官方 API 解析失败: {exc}") from exc

    def _poll_batch_result(self, client: httpx.Client, batch_id: str, name: str) -> str:
        """轮询批量解析结果，返回 full_zip_url。

        官方接口：GET /api/v4/extract-results/batch/{batch_id}
        返回 data.extract_result 列表，每个文件含 state / full_zip_url。
        """
        url = self._base_url + f"/api/v4/extract-results/batch/{batch_id}"
        deadline = time.monotonic() + _POLL_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            try:
                resp = client.get(url, headers=self._headers())
                resp.raise_for_status()
                body = resp.json()
            except Exception as exc:
                logger.warning("[MinerU官方] 轮询 batch 失败: %s", exc)
                time.sleep(_POLL_INTERVAL_SECONDS)
                continue
            if body.get("code") != 0:
                time.sleep(_POLL_INTERVAL_SECONDS)
                continue
            data = body.get("data") or {}
            results = data.get("extract_result") or []
            for item in results:
                fname = str(item.get("file_name") or "")
                if name not in fname and fname not in name:
                    continue
                state = str(item.get("state") or "")
                if state == "done":
                    zip_url = str(item.get("full_zip_url") or "")
                    if zip_url:
                        return zip_url
                if state == "failed":
                    raise SmartAskError(detail=f"MinerU 官方解析失败: {item.get('err_msg') or '未知错误'}")
            time.sleep(_POLL_INTERVAL_SECONDS)
        raise SmartAskError(detail="MinerU 官方 API 解析超时")

    def _extract_md_from_zip(self, data: bytes) -> str:
        """从结果 ZIP 提取 full.md 内容。"""
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise SmartAskError(detail=f"MinerU 官方结果 ZIP 损坏: {exc}") from exc
        md_name = "full.md"
        if md_name in zf.namelist():
            return zf.read(md_name).decode("utf-8", errors="replace")
        # 尝试找任意 .md
        for n in zf.namelist():
            if n.endswith(".md"):
                return zf.read(n).decode("utf-8", errors="replace")
        return ""

    # ===================== local 模式（兼容保留） =====================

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
        """调用 MinerU file_parse 同步接口解析文档（local 模式）。"""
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
        """调用 MinerU tasks 异步接口：提交 → 轮询 → 取结果（local 模式）。"""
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
        """将 MinerU 真实返回归一为统一结构 {pages: [...], markdown}。"""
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
