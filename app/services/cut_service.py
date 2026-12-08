"""切分业务服务：按一级/二级标题切分、LLM 摘要关键词、审核入库。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import delete, select

from app.connectors.llm import llm_client
from app.connectors.mysql import SessionLocal
from app.connectors.redis import get_redis
from app.core.constants import FileStatus, ReviewStatus
from app.core.exceptions import (
    ErrorCode,
    FileNotFoundError,
    InvalidParamsError,
    SmartAskError,
)
from app.core.logging import get_logger
from app.models.file_info import FileInfo
from app.models.file_slice import FileSlice
from app.services.parse_service import ParseService
from app.utils.ids import generate_id

logger: logging.Logger = get_logger("services.cut")

# 切分审核暂存 key（审核通过前切分结果先落 Redis 暂存区）
_SPLIT_STAGING_KEY = "smartask:split:staging:{file_id}"
_SPLIT_STAGING_EXPIRE_SECONDS: int = 7 * 24 * 3600

# 一级/二级标题正则（Markdown）：# 标题 / ## 标题
_H1_H2_HEADING_RE = re.compile(r"^\s*(#{1,2})\s+(.+?)\s*$", re.MULTILINE)


def _parse_heading_levels(markdown: str) -> list[dict[str, Any]]:
    """解析 markdown 中一级/二级标题位置。

    返回按出现顺序排列的 [{level, text, start, end}]；
    标题行自带换行并入 end，正文不含标题行。
    """
    headings: list[dict[str, Any]] = []
    for match in _H1_H2_HEADING_RE.finditer(markdown):
        level = len(match.group(1))
        text = match.group(2).strip()
        if not text:
            continue
        start = match.start()
        end = match.end()
        nl = markdown.find("\n", end)
        if nl >= 0:
            end = nl + 1
        headings.append({"level": level, "text": text, "start": start, "end": end})
    return headings


def _split_markdown_by_headings(
    markdown: str,
    split_category: str | None,
) -> list[dict[str, Any]]:
    """按一级/二级标题将 markdown 切分为片段。

    split_category 支持：
      - "h1"：仅按一级标题切分（无 H1 时降级按 H2）
      - "h2"：仅按二级标题切分（无 H2 时降级按 H1）
      - "auto"/None：优先 H1，无 H1 降级 H2
    """
    headings = _parse_heading_levels(markdown)
    if not headings:
        return [{"title": "", "content": markdown or "", "page_number": None}]

    # 归一化切分级别
    if split_category in ("h1", "h1_only"):
        selected = [h for h in headings if h["level"] == 1] or headings
    elif split_category in ("h2", "h2_only"):
        selected = [h for h in headings if h["level"] == 2] or headings
    else:  # auto / None
        h1 = [h for h in headings if h["level"] == 1]
        selected = h1 if h1 else [h for h in headings if h["level"] == 2]
        if not selected:
            selected = headings

    segments: list[dict[str, Any]] = []
    for idx, heading in enumerate(selected):
        start = heading["start"]
        end = selected[idx + 1]["start"] if idx + 1 < len(selected) else len(markdown)
        content = markdown[start:end].strip()
        if not content:
            continue
        segments.append({
            "title": heading["text"],
            "content": content,
            "page_number": None,
        })
    return segments


def _split_markdown_by_regex(
    markdown: str,
    pattern: str,
) -> list[dict[str, Any]]:
    """按正则分隔符将 markdown 切分为片段。

    以 pattern 命中的位置作为片段边界（片段标题取命中文本，内容取到下一命中）。
    正则无效或无命中时回退整篇为一个片段。
    """
    if not pattern:
        return [{"title": "", "content": markdown or "", "page_number": None}]
    try:
        compiled = re.compile(pattern, re.MULTILINE)
    except re.error:
        return [{"title": "", "content": markdown or "", "page_number": None}]
    matches = list(compiled.finditer(markdown))
    if not matches:
        return [{"title": "", "content": markdown or "", "page_number": None}]

    segments: list[dict[str, Any]] = []
    for idx, match in enumerate(matches):
        title = match.group(0).strip() or ""
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(markdown)
        content = markdown[start:end].strip()
        if not content and not title:
            continue
        segments.append({"title": title, "content": content, "page_number": None})
    if not segments:
        return [{"title": "", "content": markdown or "", "page_number": None}]
    return segments


def _estimate_page_number(content: str, chars_per_page: int = 1500) -> int | None:
    """按字符量估算页码（MinerU 无真实页码时使用）。"""
    if not content:
        return None
    return max(1, len(content) // chars_per_page + 1)


def _parse_llm_keywords(raw: str) -> list[str]:
    """从 LLM 输出解析关键词列表（JSON 数组或逗号/顿号分隔文本）。"""
    if not raw:
        return []
    raw = raw.strip()
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(k).strip() for k in parsed if str(k).strip()][:10]
    except (TypeError, ValueError):
        pass
    parts = re.split(r"[，,、;；/|\n]+", raw)
    keywords = [p.strip().strip("\"'[]") for p in parts if p.strip().strip("\"'[]")]
    return keywords[:10]


class CutService:
    """切分域业务服务。"""

    def __init__(self) -> None:
        self._parse_service = ParseService()
        self._rule_service = None

    def _get_rule_service(self):
        """懒加载 RuleService（避免循环导入）。"""
        if self._rule_service is None:
            from app.services.rule_service import RuleService
            self._rule_service = RuleService()
        return self._rule_service

    def _resolve_split_config(self, split_template: str | None, split_category: str | None) -> tuple[str | None, str | None]:
        """解析切分配置：优先切分规则模板，其次显式 split_category。

        返回 (split_category, split_rule_text)；split_rule_text 为 regex 时的正则。
        """
        if split_template:
            try:
                rule_set = self._get_rule_service().load_rule_set(split_template)
                items = rule_set.get("items") or []
                for item in items:
                    if str(item.get("entity_type") or "").strip() == "split":
                        strategy = str(item.get("attr_name") or "").strip() or "auto"
                        rule_text = str(item.get("rule_text") or "").strip()
                        return strategy, rule_text
            except Exception as exc:  # noqa: BLE001 - 模板不可用回退
                logger.warning("切分规则模板加载失败，回退默认: %s", exc)
        return split_category or "auto", None

    def split(
        self,
        file_id: str,
        split_category: str | None = None,
        split_template: str | None = None,
    ) -> list[FileSlice]:
        """按切分规则切分文档并生成 FileSlice 列表（含 LLM 摘要/关键词）。

        split_category: 显式切分策略（h1/h2/auto）。
        split_template: 切分规则模板编码（rule_category=cut），
            从模板规则项（entity_type="split"）读取切分策略；
            优先于 split_category。策略为 regex 时按 rule_text 正则切分。

        结果先落 Redis 暂存（审核通过前不直接入库 file_slice），
        审核通过（approve）后再批量写入数据库。
        """
        record = self._get_file(file_id)
        parsed = self._parse_service.parse_document(file_id)
        markdown = parsed.get("markdown") or ""
        if not markdown.strip():
            raise SmartAskError(ErrorCode.SLICE_PARSE_FAILED, "文档解析结果为空，无法切分")

        split_category, split_rule_text = self._resolve_split_config(split_template, split_category)
        if split_category == "regex" and split_rule_text:
            segments = _split_markdown_by_regex(markdown, split_rule_text)
        else:
            segments = _split_markdown_by_headings(markdown, split_category)
        if not segments:
            raise SmartAskError(ErrorCode.SLICE_PARSE_FAILED, "未识别到可切分的标题结构")

        slices: list[dict[str, Any]] = []
        for idx, seg in enumerate(segments, start=1):
            content = seg["content"]
            page_number = seg.get("page_number") or _estimate_page_number(content)
            summary, keywords = self._summarize(content, seg.get("title") or "")
            slices.append({
                "slice_id": generate_id("slice_"),
                "file_id": file_id,
                "chunk_index": idx,
                "chunk_content": content,
                "page_number": page_number,
                "summary": summary,
                "keywords": keywords or [],
                "chunk_location": {"title": seg.get("title") or "", "category": split_category or "auto"},
                "review_status": ReviewStatus.PENDING.value,
            })

        # 暂存切分结果（Redis 不可用时仅在内存返回，不落库）
        redis = get_redis()
        if redis is not None:
            try:
                redis.setex(
                    _SPLIT_STAGING_KEY.format(file_id=file_id),
                    _SPLIT_STAGING_EXPIRE_SECONDS,
                    json.dumps(slices, ensure_ascii=False),
                )
            except Exception as exc:  # noqa: BLE001 - 缓存失败不影响主流程
                logger.warning("切分结果暂存失败（忽略）: %s", exc)

        # 更新文件状态
        self._update_file_status(file_id, FileStatus.SLICING)
        return self._build_orm_slices(slices)

    def overview(self, file_id: str) -> list[dict[str, Any]]:
        """返回切分结果概览：[{sort_id, segments_id, title}]。

        优先读 Redis 暂存；无暂存时读库（已审核入库的切片）。
        """
        redis = get_redis()
        if redis is not None:
            cached = redis.get(_SPLIT_STAGING_KEY.format(file_id=file_id))
            if cached:
                try:
                    data = json.loads(cached)
                except (TypeError, ValueError):
                    data = None
                if data:
                    return [
                        {
                            "sort_id": item["chunk_index"],
                            "segments_id": item["slice_id"],
                            "title": (item.get("chunk_location") or {}).get("title") or "",
                        }
                        for item in data
                    ]
        with SessionLocal() as db:
            stmt = select(FileSlice).where(
                FileSlice.file_id == file_id,
            ).order_by(FileSlice.chunk_index.asc())
            rows = list(db.execute(stmt).scalars().all())
        return [
            {
                "sort_id": row.chunk_index,
                "segments_id": row.slice_id,
                "title": (row.chunk_location or {}).get("title") or "",
            }
            for row in rows
        ]

    def segments(self, file_id: str, segments_id: str) -> dict[str, Any]:
        """按 segments_id 返回单个切分片段详情（先查 Redis 暂存，再查库）。"""
        redis = get_redis()
        if redis is not None:
            cached = redis.get(_SPLIT_STAGING_KEY.format(file_id=file_id))
            if cached:
                try:
                    data = json.loads(cached)
                except (TypeError, ValueError):
                    data = None
                if data:
                    for item in data:
                        if item.get("slice_id") == segments_id:
                            return self._to_segment_dict(item)
        with SessionLocal() as db:
            row = db.get(FileSlice, segments_id)
            if row is None:
                raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, f"切片不存在: {segments_id}")
            return self._to_segment_dict(row)

    def update_segment(
        self,
        segments_id: str,
        content: str | None = None,
        abstract: str | None = None,
        keywords: list[str] | None = None,
    ) -> dict[str, Any]:
        """更新切分片段（内容/摘要/关键词）。

        优先更新 Redis 暂存区的片段；若片段已审核入库，则更新数据库记录。
        """
        if content is not None and not content.strip():
            raise InvalidParamsError("片段内容不能为空")
        redis = get_redis()
        if redis is not None:
            for file_key in self._iter_staging_keys():
                cached = redis.get(file_key)
                if not cached:
                    continue
                try:
                    data = json.loads(cached)
                except (TypeError, ValueError):
                    continue
                for item in data:
                    if item.get("slice_id") == segments_id:
                        if content is not None:
                            item["chunk_content"] = content
                        if abstract is not None:
                            item["summary"] = abstract
                        if keywords is not None:
                            item["keywords"] = keywords
                        redis.setex(
                            file_key,
                            _SPLIT_STAGING_EXPIRE_SECONDS,
                            json.dumps(data, ensure_ascii=False),
                        )
                        return self._to_segment_dict(item)
        with SessionLocal() as db:
            row = db.get(FileSlice, segments_id)
            if row is None:
                raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, f"切片不存在: {segments_id}")
            if content is not None:
                row.chunk_content = content
            if abstract is not None:
                row.summary = abstract
            if keywords is not None:
                row.keywords = keywords
            db.commit()
            db.refresh(row)
            return self._to_segment_dict(row)

    def delete_segment(self, segment_id: str) -> dict[str, Any]:
        """删除切分片段（先查 Redis 暂存区，再查库）。"""
        redis = get_redis()
        if redis is not None:
            for file_key in self._iter_staging_keys():
                cached = redis.get(file_key)
                if not cached:
                    continue
                try:
                    data = json.loads(cached)
                except (TypeError, ValueError):
                    continue
                for i, item in enumerate(data):
                    if item.get("slice_id") == segment_id:
                        data.pop(i)
                        redis.setex(
                            file_key,
                            _SPLIT_STAGING_EXPIRE_SECONDS,
                            json.dumps(data, ensure_ascii=False),
                        )
                        return {"deleted": True, "segment_id": segment_id}
        with SessionLocal() as db:
            row = db.get(FileSlice, segment_id)
            if row is None:
                raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, f"切片不存在: {segment_id}")
            db.delete(row)
            db.commit()
            return {"deleted": True, "segment_id": segment_id}

    def add_segment(self, file_id: str, content: str, title: str | None = None) -> dict[str, Any]:
        """手动新增切分片段到暂存区（审核通过后随批量一起入库/Milvus）。"""
        file_id = str(file_id or "").strip()
        content = str(content or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        if not content:
            raise InvalidParamsError("片段内容不能为空")
        redis = get_redis()
        if redis is None:
            raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, "Redis 不可用，无法新增片段")
        key = _SPLIT_STAGING_KEY.format(file_id=file_id)
        cached = redis.get(key)
        data = []
        if cached:
            try:
                data = json.loads(cached)
            except (TypeError, ValueError):
                data = []
        new_slice = {
            "slice_id": generate_id("slice_"),
            "file_id": file_id,
            "chunk_index": max([item.get("chunk_index", 0) for item in data] or [0]) + 1,
            "chunk_content": content,
            "page_number": None,
            "summary": None,
            "keywords": [],
            "chunk_location": {"title": title or "", "category": "manual"},
            "review_status": ReviewStatus.PENDING.value,
        }
        data.append(new_slice)
        redis.setex(key, _SPLIT_STAGING_EXPIRE_SECONDS, json.dumps(data, ensure_ascii=False))
        logger.info("[切分审核] 手动新增片段 %s 到文件 %s 暂存", new_slice["slice_id"], file_id)
        return self._to_segment_dict(new_slice)

    def embed_segment(self, file_id: str, segments_id: str) -> dict[str, Any]:
        """单条片段向量化并写入 Milvus（片段级入 Milvus 操作）。"""
        from app.connectors.milvus import milvus_client
        from app.utils.embedding import embed_texts

        seg = self.segments(file_id, segments_id)
        content = str(seg.get("segments_content") or "")
        if not content:
            raise InvalidParamsError("片段内容为空，无法入库")
        vectors = embed_texts([content])
        payload = {
            "file_id": file_id,
            "chunk_index": 0,
            "content": content[:500],
            "title": (seg.get("chunk_location") or {}).get("title") if isinstance(seg.get("chunk_location"), dict) else None,
        }
        milvus_client.create_collection_if_missing()
        milvus_client.insert_vectors([segments_id], vectors, [payload])
        logger.info("[切分审核] 片段 %s 已写入 Milvus（文件 %s）", segments_id, file_id)
        return {"embedded": True, "segment_id": segments_id, "file_id": file_id}

    def re_split(self, file_id: str) -> list[FileSlice]:
        """重新切分：删除既有切片并重新执行 split。"""
        with SessionLocal() as db:
            db.execute(delete(FileSlice).where(FileSlice.file_id == file_id))
            db.commit()
        redis = get_redis()
        if redis is not None:
            redis.delete(_SPLIT_STAGING_KEY.format(file_id=file_id))
        return self.split(file_id)

    def approve(
        self,
        file_id: str,
        audit: int,
        reason: str = "",
    ) -> dict[str, Any]:
        """切分审核入库。

        audit: 1=通过（暂存切片批量写入 file_slice + 向量化写入 Milvus），
        0=驳回（暂存丢弃，file 状态置 failed）。
        """
        logger.info("[切分审核] 文件 %s 审核，audit=%s", file_id, audit)
        redis = get_redis()
        if audit == 1:
            cached = redis.get(_SPLIT_STAGING_KEY.format(file_id=file_id)) if redis else None
            if not cached:
                logger.warning("[切分审核] 文件 %s 无待审核的切分暂存", file_id)
                raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, f"文件 {file_id} 无待审核的切分暂存")
            try:
                data = json.loads(cached)
            except (TypeError, ValueError) as exc:
                logger.error("[切分审核] 文件 %s 切分暂存数据损坏", file_id)
                raise SmartAskError(ErrorCode.SLICE_PARSE_FAILED, "切分暂存数据损坏") from exc
            if not data:
                logger.warning("[切分审核] 文件 %s 切分暂存为空", file_id)
                raise SmartAskError(ErrorCode.SLICE_NOT_FOUND, f"文件 {file_id} 无待审核的切分暂存")
            # 写 MySQL file_slice
            with SessionLocal() as db:
                db.execute(delete(FileSlice).where(FileSlice.file_id == file_id))
                for item in data:
                    db.add(FileSlice(
                        slice_id=item["slice_id"],
                        file_id=item["file_id"],
                        chunk_index=item["chunk_index"],
                        chunk_content=item["chunk_content"],
                        page_number=item.get("page_number"),
                        summary=item.get("summary"),
                        keywords=item.get("keywords") or [],
                        chunk_location=item.get("chunk_location"),
                        review_status=ReviewStatus.APPROVED.value,
                    ))
                db.commit()
            logger.info("[切分审核] 文件 %s 审核通过，MySQL 写入 %d 个切片", file_id, len(data))
            # 向量化 + 写入 Milvus
            self._write_slices_to_milvus(file_id, data)
            if redis:
                redis.delete(_SPLIT_STAGING_KEY.format(file_id=file_id))
            self._update_file_status(file_id, FileStatus.DONE, "切分审核通过")
            count = len(data)
            logger.info("[切分审核] 文件 %s 审核完成，共 %d 切片已入 Milvus", file_id, count)
            self._update_cut_task_status(file_id, "imported", "切分审核通过，已入库")
            return {"approved": True, "file_id": file_id, "slice_count": count}
        # audit == 0：驳回
        if redis:
            redis.delete(_SPLIT_STAGING_KEY.format(file_id=file_id))
        self._update_file_status(file_id, FileStatus.FAILED, reason or "切分审核驳回")
        logger.info("[切分审核] 文件 %s 审核驳回: %s", file_id, reason)
        self._update_cut_task_status(file_id, "rejected", reason or "切分审核驳回")
        return {"approved": False, "file_id": file_id, "reason": reason}

    def _update_cut_task_status(self, file_id: str, status: str, message: str) -> None:
        """更新该文件最新切分任务的状态（审核通过->imported，驳回->rejected）。

        通过 file_process_task 按 file_id + task_type='cut' 查最新（未删除）任务。
        """
        try:
            from app.models.file_process_task import FileProcessTask
            with SessionLocal() as db:
                task = db.scalar(
                    select(FileProcessTask)
                    .where(
                        FileProcessTask.file_id == file_id,
                        FileProcessTask.task_type == "cut",
                        FileProcessTask.is_deleted == 0,
                    )
                    .order_by(FileProcessTask.create_at.desc()),
                )
                if task is not None:
                    task.status = status
                    task.stage = "import_done" if status == "imported" else "rejected"
                    task.error_msg = message if status == "rejected" else None
                    db.commit()
                    logger.info("[切分审核] 任务 %s 状态更新为 %s", task.task_id, status)
        except Exception as exc:  # noqa: BLE001 - 任务更新失败不影响审核主流程
            logger.warning("更新切分任务状态失败: file_id=%s error=%s", file_id, exc)

    def _write_slices_to_milvus(self, file_id: str, data: list[dict[str, Any]]) -> None:
        """将切片向量化并写入 Milvus（审核通过后调用）。"""
        from app.connectors.milvus import milvus_client
        from app.utils.embedding import embed_texts

        texts = [str(item.get("chunk_content") or "") for item in data]
        try:
            vectors = embed_texts(texts) if texts else []
            payloads = [
                {
                    "file_id": file_id,
                    "chunk_index": item.get("chunk_index"),
                    "content": (str(item.get("chunk_content") or ""))[:500],
                    "title": ((item.get("chunk_location") or {}).get("title") if isinstance(item.get("chunk_location"), dict) else None),
                }
                for item in data
            ]
            ids = [str(item["slice_id"]) for item in data]
            if ids:
                milvus_client.create_collection_if_missing()
                milvus_client.insert_vectors(ids, vectors, payloads)
                logger.info("[切分审核] 文件 %s Milvus 入库完成，%d 条向量", file_id, len(ids))
        except Exception as exc:  # noqa: BLE001 - Milvus 失败不阻断审核，记日志
            logger.error("[切分审核] 文件 %s Milvus 入库失败: %s", file_id, exc)

    # ---- 内部辅助 ----

    def _get_file(self, file_id: str) -> FileInfo:
        """按 ID 获取文件记录。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            return record

    def _update_file_status(
        self,
        file_id: str,
        status: FileStatus,
        reason: str | None = None,
    ) -> None:
        """更新文件状态。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None:
                return
            record.status = status.value
            if reason is not None:
                record.reason = reason
            db.commit()

    def _summarize(self, content: str, title: str) -> tuple[str | None, list[str]]:
        """调用 LLM 生成切片摘要与关键词；LLM 失败时降级返回 None/[]。"""
        if not content.strip():
            return None, []
        snippet = content[:4000]
        prompt = ("你是铁路故障文档切分助手。请对给定片段生成一段简洁中文摘要（≤200字），"
                  "并给出 3~8 个关键词（JSON 字符串数组）。"
                  f"\n片段标题: {title}\n片段内容:\n{snippet}")
        try:
            raw = llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": "你是铁路技术文档处理助手，输出严格 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=600,
            )
            summary, keywords = self._split_summary_keywords(raw)
            return summary, keywords
        except SmartAskError as exc:
            logger.warning("切片摘要生成失败（降级）: %s", exc.detail)
            return None, []

    def _split_summary_keywords(self, raw: str) -> tuple[str | None, list[str]]:
        """从 LLM 输出分离摘要与关键词。"""
        if not raw:
            return None, []
        raw = raw.strip()
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                summary = str(parsed.get("summary") or "").strip() or None
                kw = parsed.get("keywords") or []
                if isinstance(kw, str):
                    kw = _parse_llm_keywords(kw)
                return summary, [str(k).strip() for k in kw if str(k).strip()][:10]
        except (TypeError, ValueError):
            pass
        # 非 JSON 时尝试按常见分隔解析
        m = re.search(r"(?:摘要|summary)[:：]\s*([^\n]+)", raw, re.IGNORECASE)
        summary = m.group(1).strip() if m else (raw[:120] or None)
        keywords = _parse_llm_keywords(raw)
        return summary or None, keywords

    def _build_orm_slices(self, data: list[dict[str, Any]]) -> list[FileSlice]:
        """将暂存 dict 转换为未持久化的 FileSlice ORM 对象（供返回展示）。

        注意：这些对象不通过 db.add 入库；审核通过（approve）时才批量落库。
        """
        return [
            FileSlice(
                slice_id=item["slice_id"],
                file_id=item["file_id"],
                chunk_index=item["chunk_index"],
                chunk_content=item["chunk_content"],
                page_number=item.get("page_number"),
                summary=item.get("summary"),
                keywords=item.get("keywords") or [],
                chunk_location=item.get("chunk_location"),
                review_status=ReviewStatus(item.get("review_status") or "pending"),
            )
            for item in data
        ]

    def _to_segment_dict(self, item: Any) -> dict[str, Any]:
        """把暂存 dict 或 FileSlice ORM 统一转为片段 dict。"""
        if isinstance(item, dict):
            return {
                "doc_id": item.get("file_id", ""),
                "segments_id": item.get("slice_id", ""),
                "segments_content": item.get("chunk_content", ""),
                "page": item.get("page_number"),
                "abstract": item.get("summary"),
                "keyword": item.get("keywords"),
                "chunk_location": item.get("chunk_location"),
            }
        return {
            "doc_id": item.file_id,
            "segments_id": item.slice_id,
            "segments_content": item.chunk_content,
            "page": item.page_number,
            "abstract": item.summary,
            "keyword": item.keywords,
            "chunk_location": item.chunk_location,
        }

    def _iter_staging_keys(self) -> list[str]:
        """列出全部切分暂存 key（Redis KEYS 模式，规模小可直接扫）。"""
        redis = get_redis()
        if redis is None:
            return []
        try:
            return list(redis.scan_iter(match="smartask:split:staging:*"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("扫描切分暂存 key 失败: %s", exc)
            return []