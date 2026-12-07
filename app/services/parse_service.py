"""文档解析业务服务：调用 MinerU 解析文档、结果暂存 Redis、文本清洗。"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from typing import Any

from app.connectors.mineru import mineru_client
from app.connectors.mysql import SessionLocal
from app.connectors.redis import get_redis
from app.core.exceptions import FileNotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.file_info import FileInfo
from app.utils.text import clean_whitespace, strip_page_numbers

logger: logging.Logger = get_logger("services.parse")

_PARSE_CACHE_KEY = "smartask:parse:{file_id}"
_PARSE_CACHE_EXPIRE_SECONDS: int = 7 * 24 * 3600


class ParseService:
    """文档解析域业务服务。"""

    def parse_document(self, file_id: str) -> dict[str, Any]:
        """解析文档为 {pages, markdown}，结果暂存 Redis（Redis 不可用时跳过缓存）。

        流程：从 MinIO 下载原文件到临时目录 -> mineru_client.parse_document
        -> 暂存 Redis 缓存 -> 返回统一结构 {pages, markdown}。
        """
        # 1) 缓存命中直接返回
        redis = get_redis()
        if redis is not None:
            cached = redis.get(_PARSE_CACHE_KEY.format(file_id=file_id))
            if cached:
                try:
                    return json.loads(cached)
                except (TypeError, ValueError):
                    logger.warning("解析缓存损坏，重新解析: file_id=%s", file_id)

        # 2) 取文件记录并下载
        record = self._get_file(file_id)
        object_name = record.file_path or f"{record.file_id}{os.path.splitext(record.original_name or "")[1].lower()}"
        tmp_path = ""
        try:
            with tempfile.NamedTemporaryFile(delete=False) as tmp:
                tmp_path = tmp.name
            minio_client.download_file(object_name, tmp_path)
            result: dict[str, Any] = mineru_client.parse_document(tmp_path)
        except SmartAskError:
            raise
        except OSError as exc:
            raise SmartAskError(detail=f"解析文件下载失败: {exc}") from exc
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        # 3) 暂存结果
        if redis is not None:
            try:
                redis.setex(
                    _PARSE_CACHE_KEY.format(file_id=file_id),
                    _PARSE_CACHE_EXPIRE_SECONDS,
                    json.dumps(result, ensure_ascii=False),
                )
            except Exception as exc:  # noqa: BLE001 - 缓存失败不影响主流程
                logger.warning("解析结果暂存 Redis 失败（忽略）: %s", exc)
        return result

    def clean_text(self, markdown: str) -> str:
        """清洗 MinerU 输出的 Markdown：去页码行、压缩空白、折叠空行。"""
        if not markdown:
            return ""
        text = strip_page_numbers(markdown)
        text = clean_whitespace(text)
        lines = [line.rstrip() for line in text.splitlines()]
        out: list[str] = []
        prev_blank = False
        for line in lines:
            blank = not line.strip()
            if blank and prev_blank:
                continue
            out.append(line)
            prev_blank = blank
        return "\n".join(out).strip()

    def _get_file(self, file_id: str) -> FileInfo:
        """按 ID 获取文件记录，不存在抛 FileNotFoundError。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            return record