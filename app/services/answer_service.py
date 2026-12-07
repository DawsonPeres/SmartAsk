"""答案生成服务：上下文拼装 + LLM 流式答案生成。"""
from __future__ import annotations

from typing import Any, Callable

from app.connectors.llm import LLMClient, llm_client
from app.core.logging import get_logger

logger = get_logger("services.answer")

_SYSTEM_PROMPT: str = (
    "你是一个专业的轨道交通检修智能问答助手。\n"
    "请严格依据【知识库上下文】中的图谱推理链与文档证据作答，不要编造不存在的事实；\n"
    "若上下文不足以回答，请明确说明“当前知识库未找到充分依据”。\n"
    "回答使用中文，条理清晰、简明扼要。"
)


def _get(item: Any, *keys: str, default: Any = None) -> Any:
    """兼容 dict 与 ORM/对象两种形态的字段读取。"""
    for key in keys:
        if isinstance(item, dict):
            if key in item and item[key] is not None:
                return item[key]
        else:
            try:
                value = getattr(item, key, None)
            except Exception:  # noqa: BLE001
                value = None
            if value is not None:
                return value
    return default


def _score_text(value: Any) -> str:
    try:
        return f"{float(value):.3f}"
    except (TypeError, ValueError):
        return str(value)


class AnswerService:
    """答案生成服务：上下文拼装与 LLM 流式生成。"""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm: LLMClient = llm or llm_client

    # ---------- 对外接口 ----------
    def generate(
        self,
        context: str,
        question: str,
        knowledge_id: int | str | None = None,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        """LLM 流式生成答案；每个增量 token 回调 on_token，返回完整答案文本。"""
        user = f"【知识库上下文】\n{context}\n\n【用户问题】\n{question}"
        messages: list[dict[str, str]] = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]
        buffer: list[str] = []

        def _forward(token: str) -> None:
            buffer.append(token)
            if on_token is not None:
                on_token(token)

        self._llm.stream_chat(messages, on_token=_forward, temperature=0.3, max_tokens=2000)
        return "".join(buffer)

    def build_context(
        self,
        kg_triples: list[Any] | None = None,
        doc_chunks: list[Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        """拼装上下文：图谱推理链 + 文档证据 + 最近对话历史。"""
        triples = kg_triples or []
        chunks = doc_chunks or []
        history = conversation_history or []
        sections: list[str] = []

        # 1) 图谱推理链
        if triples:
            lines = []
            for t in triples[:30]:
                src = _get(t, "from", "from_", "source_entity", "head", default="?")
                rel = _get(t, "relation", "relation_name", "rel", default="?")
                dst = _get(t, "to", "to_entity", "target_entity", "tail", default="?")
                lines.append(f"- {src} --{rel}--> {dst}")
            sections.append("【图谱推理链】\n" + "\n".join(lines) + f"\n（共 {len(triples)} 条三元组）")
        else:
            sections.append("【图谱推理链】\n（当前知识库未检索到图谱证据）")

        # 2) 文档证据
        if chunks:
            items = []
            for i, c in enumerate(chunks[:10], start=1):
                content = str(_get(c, "content", "text", "chunk_content", default="")).strip()
                score = _score_text(_get(c, "score", "similarity", "distance", default=0.0))
                doc = _get(c, "doc_id", "file_id", "doc_title", default="")
                items.append(f"[{i}] (相似度 {score}, 文档 {doc}) {content}")
            sections.append("【文档证据】\n" + "\n".join(items))
        else:
            sections.append("【文档证据】\n（当前知识库未检索到文档证据）")

        # 3) 最近对话历史（最近 6 轮）
        if history:
            lines = []
            for m in history[-6:]:
                role = str(_get(m, "role", default="user"))
                content = str(_get(m, "content", default="")).strip()
                label = "用户" if role == "user" else ("助手" if role == "assistant" else role)
                lines.append(f"{label}：{content}")
            sections.append("【对话历史】\n" + "\n".join(lines))
        else:
            sections.append("【对话历史】\n（无历史对话）")

        return "\n\n".join(sections)