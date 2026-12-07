"""会话服务：会话 CRUD、分组列表、消息、摘要压缩与三级存储历史。

三级存储：会话（QaConversation）→ 对话段（按意图/时间间隙切分）→ 单轮明细（用户问+助手答）。
摘要压缩：summary_status 流转 1-生成中 2-生成成功 3-未生成；
优先投递 Redis 任务队列异步执行，Redis 不可用时回退为当前线程内联执行。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.connectors.mysql import SessionLocal
from app.connectors.redis import get_redis
from app.connectors.llm import LLMClient, llm_client
from app.core.constants import REDIS_KEY
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models.conversation import QaConversation
from app.models.message import QaMessage
from app.models.knowledge_source import QaMessageKnowledgeSource
from app.utils.ids import generate_id

logger = get_logger("services.conversation")

# 摘要状态常量（与 qa_conversation.summary_status 一致）
SUMMARY_GENERATING = 1
SUMMARY_SUCCESS = 2
SUMMARY_NONE = 3

_SUMMARY_PROMPT: str = (
    "请对以下轨道交通检修问答会话生成一段简洁的中文摘要（200 字以内），"
    "概括用户的核心问题与最终结论，不要输出多余内容：\n\n"
)


def _coerce_knowledge_id(knowledge_id: int | str | None) -> int | None:
    """knowledge_id 兼容 str/int/None，字符串数字转 int。"""
    if knowledge_id is None:
        return None
    if isinstance(knowledge_id, int):
        return knowledge_id
    text = str(knowledge_id).strip()
    try:
        return int(text) if text else None
    except ValueError:
        return None


class ConversationService:
    """会话服务：无参构造，内部 SessionLocal() 自取会话。"""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm: LLMClient = llm or llm_client

    # ===================== 会话 ======================
    def create(
        self,
        user_id: int | None,
        knowledge_id: int | str | None = None,
        first_message: str | None = None,
    ) -> dict[str, Any]:
        """创建会话，返回会话字典。first_message 非空时同时写入首条用户消息。"""
        conversation_id = generate_id("conv")
        title = self._default_title(first_message)
        with SessionLocal() as db:
            conversation = QaConversation(
                conversation_id=conversation_id,
                user_id=user_id,
                title=title,
                knowledge_id=_coerce_knowledge_id(knowledge_id),
                summary_status=SUMMARY_NONE,
                status=1,
                message_count=0,
            )
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
            if first_message and first_message.strip():
                self.append_message(
                    conversation_id=conversation_id,
                    role="user",
                    content=first_message.strip(),
                    knowledge_id=_coerce_knowledge_id(knowledge_id),
                )
        return self._conversation_to_dict(conversation)

    def get(self, conversation_id: str) -> dict[str, Any] | None:
        """按 conversation_id 查询会话（含逻辑删除过滤），不存在返回 None。"""
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            return self._conversation_to_dict(row) if row else None

    def list(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """会话列表（按今天/近7天/近30天/更早分组）。

        page/page_size 作用于每个分组：每组最多返回 page_size 条，
        按 (page-1)*page_size 偏移。返回 {today, last_7_days, last_30_days, earlier, total}。
        """
        page = max(1, page)
        page_size = max(1, min(100, page_size))
        now = datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        seven_ago = today_start - timedelta(days=6)
        thirty_ago = today_start - timedelta(days=29)
        with SessionLocal() as db:
            q = db.query(QaConversation).filter(
                QaConversation.user_id == user_id,
                QaConversation.is_deleted == 0,
                QaConversation.status == 1,
            )
            total = q.count()
            rows = q.order_by(
                QaConversation.last_message_time.desc(),
                QaConversation.create_time.desc(),
            ).all()
        grouped: dict[str, list[dict[str, Any]]] = {
            "today": [],
            "last_7_days": [],
            "last_30_days": [],
            "earlier": [],
        }
        for row in rows:
            created = row.create_time
            if created >= today_start:
                grouped["today"].append(self._conversation_to_dict(row))
            elif created >= seven_ago:
                grouped["last_7_days"].append(self._conversation_to_dict(row))
            elif created >= thirty_ago:
                grouped["last_30_days"].append(self._conversation_to_dict(row))
            else:
                grouped["earlier"].append(self._conversation_to_dict(row))
        offset = (page - 1) * page_size
        for key in grouped:
            grouped[key] = grouped[key][offset : offset + page_size]
        grouped["total"] = total
        return grouped

    def list_grouped(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """list 的别名（路由层兼容），语义一致。"""
        return self.list(user_id, page, page_size)

    def delete(self, conversation_id: str) -> bool:
        """逻辑删除会话（is_deleted=1, status=0），返回 True；不存在抛 NotFoundError。"""
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            row.is_deleted = 1
            row.status = 0
            db.commit()
        return True

    # ===================== 消息 ======================
    def get_messages(self, conversation_id: str) -> dict[str, Any]:
        """会话内消息列表（含知识来源溯源），返回 {conversation_id, items, total}。"""
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            messages = (
                db.query(QaMessage)
                .filter(QaMessage.conversation_id == conversation_id, QaMessage.is_deleted == 0)
                .order_by(QaMessage.sequence.asc(), QaMessage.create_time.asc())
                .all()
            )
            sources = (
                db.query(QaMessageKnowledgeSource)
                .filter(QaMessageKnowledgeSource.message_id.in_([m.message_id for m in messages]))
                .all()
            ) if messages else []
        source_map: dict[str, list[QaMessageKnowledgeSource]] = {}
        for s in sources:
            source_map.setdefault(s.message_id, []).append(s)
        items = [self._message_to_dict(m, source_map.get(m.message_id, [])) for m in messages]
        return {
            "conversation_id": conversation_id,
            "items": items,
            "total": len(items),
        }

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        knowledge_id: int | str | None = None,
        intent_code: str | None = None,
        status: int = 1,
        error_code: str | None = None,
        error_msg: str | None = None,
    ) -> dict[str, Any]:
        """追加一条消息并更新会话 last_message_time/message_count，返回消息字典。"""
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            sequence = self._next_sequence(db, conversation_id)
            message_id = generate_id("msg")
            message = QaMessage(
                message_id=message_id,
                conversation_id=conversation_id,
                role=role,
                content=content,
                knowledge_id=_coerce_knowledge_id(knowledge_id),
                intent_code=intent_code,
                status=status,
                sequence=sequence,
                error_code=error_code,
                error_msg=error_msg,
            )
            db.add(message)
            row.last_message_time = datetime.now()
            row.message_count = (row.message_count or 0) + 1
            db.commit()
            db.refresh(message)
            return self._message_to_dict(message, [])

    def save_knowledge_sources(
        self,
        message_id: str,
        sources: list[dict[str, Any]],
    ) -> None:
        """保存消息引用的知识来源（doc_id/doc_title/similarity/content_snippet）。"""
        if not sources:
            return
        with SessionLocal() as db:
            for s in sources[:20]:
                db.add(
                    QaMessageKnowledgeSource(
                        message_id=message_id,
                        knowledge_id=_coerce_knowledge_id(s.get("knowledge_id")),
                        doc_id=str(s.get("doc_id") or "") or None,
                        doc_title=str(s.get("doc_title") or "") or None,
                        similarity=s.get("similarity") if s.get("similarity") is not None else s.get("score"),
                        content_snippet=str(s.get("content_snippet") or s.get("content") or "")[:500] or None,
                    )
                )
            db.commit()

    # ===================== 摘要压缩 ======================
    def summarize(self, conversation_id: str) -> dict[str, Any]:
        """异步摘要压缩：置 summary_status=1 后投递 Redis 任务队列；

        Redis 不可用时回退内联执行。返回 {conversation_id, summary_status, message}。
        """
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            row.summary_status = SUMMARY_GENERATING
            db.commit()
        redis = get_redis()
        if redis is not None:
            try:
                redis.rpush(
                    REDIS_KEY["task_queue"],
                    json.dumps(
                        {
                            "type": "conversation_summarize",
                            "conversation_id": conversation_id,
                        },
                        ensure_ascii=False,
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - 投递失败回退内联
                logger.warning("摘要任务投递失败，回退内联执行: %s", exc)
                return self._execute_summarize(conversation_id)
            return {
                "conversation_id": conversation_id,
                "summary_status": SUMMARY_GENERATING,
                "message": "摘要任务已提交，异步生成中",
            }
        return self._execute_summarize(conversation_id)

    def _execute_summarize(self, conversation_id: str) -> dict[str, Any]:
        """实际执行摘要生成（可被后台 worker 调用）：LLM 生成摘要并流转状态。"""
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            messages = (
                db.query(QaMessage)
                .filter(QaMessage.conversation_id == conversation_id, QaMessage.is_deleted == 0)
                .order_by(QaMessage.sequence.asc())
                .all()
            )
            transcript = "\n".join(
                f"{m.role}: {m.content[:200]}" for m in messages[-20:]
            )
        summary: str | None = None
        try:
            summary = self._llm.chat_completion(
                [
                    {"role": "system", "content": "你是轨道交通检修领域的文档摘要助手。"},
                    {"role": "user", "content": _SUMMARY_PROMPT + transcript},
                ],
                temperature=0.2,
                max_tokens=500,
            )
        except Exception as exc:  # noqa: BLE001 - 摘要失败置回未生成
            logger.warning("会话摘要生成失败: %s", exc)
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            if summary:
                row.conversation_summary = summary.strip()
                row.summary_status = SUMMARY_SUCCESS
                row.summary_generate_time = datetime.now()
            else:
                row.summary_status = SUMMARY_NONE
            db.commit()
        return {
            "conversation_id": conversation_id,
            "summary_status": row.summary_status,
            "conversation_summary": row.conversation_summary,
            "message": "摘要生成完成" if summary else "摘要生成失败",
        }

    # ===================== 三级存储历史 ======================
    def get_history(
        self,
        conversation_id: str,
        max_rounds: int = 10,
    ) -> dict[str, Any]:
        """三级存储历史：会话 → 对话段（按意图/时间间隙切分）→ 单轮明细。

        返回 {conversation_id, title, knowledge_id, create_time, total_messages,
        segments: [{segment_id, intent_code, start_time, end_time,
        turns: [{user_message: {...}, assistant_messages: [{...}]}]}]}。
        """
        with SessionLocal() as db:
            row = self._get_conversation(db, conversation_id)
            if row is None:
                raise NotFoundError("会话不存在")
            messages = (
                db.query(QaMessage)
                .filter(QaMessage.conversation_id == conversation_id, QaMessage.is_deleted == 0)
                .order_by(QaMessage.sequence.asc(), QaMessage.create_time.asc())
                .all()
            )
        segments = self._build_segments(messages, max_rounds=max_rounds)
        return {
            "conversation_id": conversation_id,
            "title": row.title,
            "knowledge_id": row.knowledge_id,
            "create_time": row.create_time,
            "last_message_time": row.last_message_time,
            "total_messages": len(messages),
            "segments": segments,
        }

    def _build_segments(
        self,
        messages: list[QaMessage],
        max_rounds: int = 10,
    ) -> list[dict[str, Any]]:
        """把消息流切分为对话段：意图变化或 >30 分钟间隙开启新段；段内按轮组织。"""
        if not messages:
            return []
        segments: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        gap = timedelta(minutes=30)
        for msg in messages:
            is_user = msg.role == "user"
            intent = msg.intent_code
            if current is None or (
                current.get("intent_code") != intent
                or (msg.create_time - (current.get("end_time") or msg.create_time)) > gap
            ):
                current = {
                    "segment_id": f"seg-{len(segments) + 1}",
                    "intent_code": intent,
                    "start_time": msg.create_time,
                    "end_time": msg.create_time,
                    "turns": [],
                }
                segments.append(current)
            current["end_time"] = max(current["end_time"], msg.create_time)
            if is_user:
                current["turns"].append(
                    {
                        "user_message": self._message_to_dict(msg, []),
                        "assistant_messages": [],
                    }
                )
            elif current["turns"]:
                current["turns"][-1]["assistant_messages"].append(self._message_to_dict(msg, []))
            else:
                # 孤立的 assistant 消息（如 system 提示）挂到段内独立条目
                current["turns"].append(
                    {
                        "user_message": None,
                        "assistant_messages": [self._message_to_dict(msg, [])],
                    }
                )
        # 限制轮数：保留最近 max_rounds 轮
        total_turns = sum(len(seg["turns"]) for seg in segments)
        if total_turns > max_rounds:
            trimmed: list[dict[str, Any]] = []
            budget = max_rounds
            for seg in segments:
                if budget <= 0:
                    continue
                turns = seg["turns"]
                if len(turns) <= budget:
                    trimmed.append(seg)
                    budget -= len(turns)
                else:
                    kept = turns[-budget:]
                    seg["turns"] = kept
                    trimmed.append(seg)
                    budget = 0
            segments = trimmed
        return segments

    # ===================== 内部工具 ======================
    def _get_conversation(self, db: Session, conversation_id: str) -> QaConversation | None:
        return (
            db.query(QaConversation)
            .filter(QaConversation.conversation_id == conversation_id, QaConversation.is_deleted == 0)
            .first()
        )

    def _next_sequence(self, db: Session, conversation_id: str) -> int:
        max_seq = (
            db.query(func.max(QaMessage.sequence))
            .filter(QaMessage.conversation_id == conversation_id)
            .scalar()
        )
        return int(max_seq or 0) + 1

    def _default_title(self, first_message: str | None) -> str:
        """默认标题：取首条消息前 20 字，否则固定文案。"""
        text = (first_message or "").strip()
        return text[:20] if text else "新会话"

    def _conversation_to_dict(self, row: QaConversation) -> dict[str, Any]:
        return {
            "conversation_id": row.conversation_id,
            "title": row.title,
            "user_id": row.user_id,
            "knowledge_id": row.knowledge_id,
            "summary_status": row.summary_status,
            "summary_status_flag": row.summary_status == SUMMARY_SUCCESS,
            "conversation_summary": row.conversation_summary,
            "summary_generate_time": row.summary_generate_time,
            "status": row.status,
            "last_message_time": row.last_message_time,
            "message_count": row.message_count,
            "create_time": row.create_time,
        }

    def _message_to_dict(
        self,
        row: QaMessage,
        sources: list[QaMessageKnowledgeSource] | None = None,
    ) -> dict[str, Any]:
        sources = sources or []
        files_traceability = [
            {
                "file_id": s.doc_id or "",
                "file_name": s.doc_title or "",
                "segments": [s.content_snippet] if s.content_snippet else [],
            }
            for s in sources
            if s.doc_id
        ]
        graph_traceability: list[dict[str, Any]] = []
        return {
            "message_id": row.message_id,
            "conversation_id": row.conversation_id,
            "role": row.role,
            "content": row.content,
            "knowledge_id": row.knowledge_id,
            "intent_code": row.intent_code,
            "status": row.status,
            "sequence": row.sequence,
            "error_code": row.error_code,
            "error_msg": row.error_msg,
            "create_time": row.create_time,
            "graph_traceability": graph_traceability,
            "files_traceability": files_traceability,
        }

    def flatten_history(self, history: dict[str, Any] | None) -> list[dict[str, str]]:
        """把三级存储历史展开为 {role, content} 列表（供上下文拼装）。"""
        if not history:
            return []
        flat: list[dict[str, str]] = []
        for seg in history.get("segments") or []:
            for turn in seg.get("turns") or []:
                user = turn.get("user_message")
                if user and user.get("content"):
                    flat.append({"role": "user", "content": str(user["content"])})
                for am in turn.get("assistant_messages") or []:
                    if am and am.get("content"):
                        flat.append({"role": "assistant", "content": str(am["content"])})
        return flat[-20:]