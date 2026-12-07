"""问答工作流：基于 7 节点状态机（意图识别→实体抽取→图谱检索→向量检索→重排→上下文拼装→生成）。

LangGraph 说明：requirements.txt 声明了 langgraph>=0.2.0，但当前运行环境未安装，
因此本模块提供等价的状态机实现（内部状态字典推进 7 节点，接口一致），
并保留 LangGraph 适配点：环境安装 langgraph 后，将 _run_workflow 替换为
StateGraph 定义即可，外部调用接口（run_stream/resume/stop）无需变化。

事件协议：on_event 每次回调 WsEnvelope 同构 dict
  {type, request_id, connection_id, timestamp, data}
type 取值见 core.constants.WS_SERVER_TYPES；data 为 StageStatusData / AnswerStreamData 同构 dict。
阶段映射：intent_recognition→意图识别，entity_alignment→实体对齐，
knowledge_acquire→知识获取（图谱+向量），doc_extract→文档证据提取，summary_output→答案生成。
"""
from __future__ import annotations

import json
import re
import threading
from typing import Any, Callable

from app.connectors.redis import get_redis
from app.core.constants import IntentCode, QaStage, REDIS_KEY
from app.core.exceptions import ErrorCode, NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.schemas.chat import AnswerStreamData, StageStatusData, WsEnvelope
from app.services.answer_service import AnswerService
from app.services.conversation_service import ConversationService
from app.services.intent_service import IntentService
from app.utils.time_utils import now_ms

logger = get_logger("services.qa_workflow")

# 工作流节点顺序
WORKFLOW_NODES: list[str] = [
    "intent_recognize",
    "entity_extract",
    "kg_retrieve",
    "vector_retrieve",
    "rerank",
    "context_build",
    "generate",
]

# 节点 -> WS 阶段类型 映射
NODE_TO_STAGE: dict[str, str] = {
    "intent_recognize": QaStage.INTENT_RECOGNITION.value,
    "entity_extract": QaStage.ENTITY_ALIGNMENT.value,
    "kg_retrieve": QaStage.KNOWLEDGE_ACQUIRE.value,
    "vector_retrieve": QaStage.KNOWLEDGE_ACQUIRE.value,
    "rerank": QaStage.KNOWLEDGE_ACQUIRE.value,
    "context_build": QaStage.DOC_EXTRACT.value,
    "generate": QaStage.SUMMARY_OUTPUT.value,
}

# 中断点：意图确认 / 实体确认
INTERRUPT_INTENT = "intent_confirm"
INTERRUPT_ENTITY = "entity_confirm"

# 状态 key 常量
_ST = {
    "question": "question",
    "knowledge_id": "knowledge_id",
    "intent": "intent",
    "entities": "entities",
    "triples": "triples",
    "chunks": "chunks",
    "reranked": "reranked",
    "context": "context",
    "answer": "answer",
    "interrupt": "interrupt",
    "status": "status",
    "finished": "finished",
    "stopped": "stopped",
    "error": "error",
}

# 简单实体正则抽取（中文连续词 / 英文字母串）
_ENTITY_RE = re.compile(r"[一-鿿]{2,12}|[A-Za-z]{2,12}")

# 实体抽取停用词
_STOPWORDS: set[str] = {
    "什么", "如何", "怎么", "怎样", "为什么", "哪些", "哪个", "是否", "是不是", "可以",
    "请问", "一下", "一个", "这个", "那个", "对于", "关于", "以及", "或者", "还有",
    "故障", "原因", "处理", "方法", "步骤", "流程", "标准", "要求", "注意", "事项",
}


class QaWorkflow:
    """问答工作流（7 节点状态机）。

    线程安全：会话状态与事件回调由锁保护；run_stream 同步执行（生成阶段内部
    流式回调），resume/stop 由路由层并发调用，通过状态字典与 Redis 检查点
    实现中断恢复。
    """

    def __init__(
        self,
        intent_service: IntentService | None = None,
        answer_service: AnswerService | None = None,
        conversation_service: ConversationService | None = None,
        retrieval_service: Any | None = None,
    ) -> None:
        """无参可用；依赖注入用于测试。RetrievalService 懒加载自 app.services.retrieval_service。"""
        self._intent: IntentService = intent_service or IntentService()
        self._answer: AnswerService = answer_service or AnswerService()
        self._conversation: ConversationService = conversation_service or ConversationService()
        self._retrieval: Any = retrieval_service
        self._instances: dict[str, dict[str, Any]] = {}
        self._callbacks: dict[str, Callable[[dict[str, Any]], None]] = {}
        self._lock: threading.Lock = threading.Lock()

    # ===================== 对外接口 ======================
    def run_stream(
        self,
        conversation_id: str,
        request_id: str,
        question: str,
        knowledge_id: int | str | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """运行一次问答工作流，逐阶段回调事件（WS 信封 dict）。返回终态字典。

        若上一轮处于中断状态（等待意图/实体确认），先恢复（发出 resumed 事件）
        再继续；支持 chat_stop 中断（stop 置 stopped 标志，生成阶段停止下发）。
        """
        question = (question or "").strip()
        if not question:
            raise SmartAskError(ErrorCode.INVALID_PARAMS, "问题不能为空")
        with self._lock:
            state = self._get_or_create_state(conversation_id)
            previous_interrupt = state.get(_ST["interrupt"])
            state[_ST["question"]] = question
            state[_ST["knowledge_id"]] = knowledge_id
            state[_ST["status"]] = "running"
            state[_ST["finished"]] = False
            state[_ST["stopped"]] = False
            state[_ST["error"]] = None
            state[_ST["interrupt"]] = None
            if on_event is not None:
                self._callbacks[conversation_id] = on_event
        if previous_interrupt in (INTERRUPT_INTENT, INTERRUPT_ENTITY):
            # 上一轮挂起确认，本轮先恢复
            if previous_interrupt == INTERRUPT_INTENT:
                self._emit(
                    on_event, request_id, "intent_recognition_status",
                    {"status": "resumed", "detail": "恢复上轮中断的意图确认", "message": "已恢复意图，继续执行"},
                )
            else:
                self._emit(
                    on_event, request_id, "entity_alignment_status",
                    {"status": "resumed", "detail": "恢复上轮中断的实体确认", "message": "已恢复实体，继续执行"},
                )
        self._checkpoint(conversation_id, state)
        try:
            result = self._run_workflow(conversation_id, request_id, state, on_event)
        except Exception as exc:  # noqa: BLE001
            logger.exception("问答工作流异常: %s", exc)
            state[_ST["status"]] = "failed"
            state[_ST["error"]] = str(exc)
            self._checkpoint(conversation_id, state)
            self._emit(
                on_event, request_id, "error",
                {"status": "failed", "detail": f"问答流程出错：{exc}", "log": str(exc)},
            )
            return self._snapshot(state)
        self._checkpoint(conversation_id, state)
        return result

    def resume(
        self,
        conversation_id: str,
        request_id: str,
        command_data: dict[str, Any],
    ) -> dict[str, Any]:
        """恢复中断的工作流。command_data 形如

        {"action": "intent_confirm"|"entity_confirm", "intent_code": str|"entity": str,
         "supplement": str|None, "intent_problems": list[str]}

        返回恢复后的工作流终态（后续节点继续执行，事件回调沿用 run_stream 注册的
        连接回调；无则静默执行）。
        """
        action = str((command_data or {}).get("action") or "")
        with self._lock:
            state = self._instances.get(conversation_id)
            if state is None:
                state = self._load_checkpoint(conversation_id)
                if state is None:
                    raise NotFoundError("工作流会话不存在")
                self._instances[conversation_id] = state
            callback = self._callbacks.get(conversation_id)
            current_interrupt = state.get(_ST["interrupt"])
            if action == "intent_confirm":
                if current_interrupt != INTERRUPT_INTENT:
                    raise SmartAskError(ErrorCode.INVALID_PARAMS, "当前不在意图确认中断点")
                intent_code = str((command_data or {}).get("intent_code") or "")
                supplement = str((command_data or {}).get("supplement") or "") or None
                intent = self._intent.confirm_intent(intent_code, supplement)
                state[_ST["intent"]] = intent
                state[_ST["interrupt"]] = None
                state[_ST["status"]] = "running"
                self._emit(
                    callback, request_id, "intent_recognition_status",
                    {"status": "confirmed", "detail": f"意图确认：{intent['intent_name']}",
                     "intent_list": [intent["intent_code"]], "message": "意图已确认，继续执行"},
                )
            elif action == "entity_confirm":
                if current_interrupt != INTERRUPT_ENTITY:
                    raise SmartAskError(ErrorCode.INVALID_PARAMS, "当前不在实体确认中断点")
                entity = str((command_data or {}).get("entity") or "").strip()
                supplement = str((command_data or {}).get("supplement") or "") or None
                if not entity:
                    raise SmartAskError(ErrorCode.INVALID_PARAMS, "实体不能为空")
                entities = list(state.get(_ST["entities"]) or [])
                if entity not in entities:
                    entities.append(entity)
                state[_ST["entities"]] = entities
                state[_ST["interrupt"]] = None
                state[_ST["status"]] = "running"
                self._emit(
                    callback, request_id, "entity_alignment_status",
                    {"status": "confirmed", "detail": f"实体确认：{entity}",
                     "entity_list": entities, "message": "实体已确认，继续执行"},
                )
            else:
                raise SmartAskError(ErrorCode.INVALID_PARAMS, f"未知恢复命令：{action}")
        self._checkpoint(conversation_id, state)
        # 继续执行剩余节点
        return self._run_workflow(conversation_id, request_id, state, callback)

    def stop(self, conversation_id: str) -> bool:
        """停止当前会话的问答流程（置 stopped 标志，生成阶段停止下发）。

        返回 True 表示会话存在并已标记停止。
        """
        with self._lock:
            state = self._instances.get(conversation_id)
            if state is None:
                state = self._load_checkpoint(conversation_id)
            if state is None:
                return False
            state[_ST["stopped"]] = True
            state[_ST["status"]] = "stopped"
            self._checkpoint(conversation_id, state)
        logger.info("会话 %s 问答流程已停止", conversation_id)
        return True

    # ===================== 7 节点状态机 ======================
    def _run_workflow(
        self,
        conversation_id: str,
        request_id: str,
        state: dict[str, Any],
        on_event: Callable[[dict[str, Any]], None] | None,
    ) -> dict[str, Any]:
        """按 WORKFLOW_NODES 顺序推进 7 节点；遇到中断（意图/实体需确认）挂起返回。

        TODO(langgraph): 环境安装 langgraph 后，用 StateGraph 重写本方法：
        graph = StateGraph(WorkflowState)；注册 7 个节点与条件边；
        thread_id=conversation_id 持久化 checkpoint（Redis/文件）。
        """
        question = state[_ST["question"]]
        knowledge_id = state[_ST["knowledge_id"]]

        # 1) 意图识别
        intent = state.get(_ST["intent"])
        if intent is None:
            self._emit(on_event, request_id, "intent_recognition_status",
                {"status": "running", "detail": "意图识别中", "log": "调用 IntentService.recognize"})
            intent = self._intent.recognize(question, knowledge_id)
            state[_ST["intent"]] = intent
            self._emit(on_event, request_id, "intent_recognition_status",
                {"status": "done", "detail": f"意图识别完成：{intent['intent_name']}",
                 "intent_list": [intent["intent_code"]], "message": intent["reasoning"]})
            if intent.get("needs_confirmation"):
                state[_ST["interrupt"]] = INTERRUPT_INTENT
                state[_ST["status"]] = "interrupted"
                self._checkpoint(conversation_id, state)
                self._emit(on_event, request_id, "wait_answer",
                    {"status": "interrupted", "detail": "意图置信度低，需用户确认",
                     "intent_list": [intent["intent_code"]], "message": "请确认意图"})
                return self._snapshot(state)

        # 2) 实体抽取
        entities = state.get(_ST["entities"])
        if entities is None:
            self._emit(on_event, request_id, "entity_alignment_status",
                {"status": "running", "detail": "实体抽取中", "log": "正则抽取 + 意图过滤"})
            entities = self._extract_entities(question, intent)
            state[_ST["entities"]] = entities
            self._emit(on_event, request_id, "entity_alignment_status",
                {"status": "done", "detail": f"实体抽取完成：{'、'.join(entities) if entities else '未识别到实体'}",
                 "entity_list": entities})
            # 知识类意图未识别到实体 → 中断请求用户确认/补充实体
            code = intent.get("intent_code") if intent else None
            if not entities and code not in (IntentCode.CHITCHAT.value, IntentCode.MANAGEMENT_PROCESS.value):
                state[_ST["interrupt"]] = INTERRUPT_ENTITY
                state[_ST["status"]] = "interrupted"
                self._checkpoint(conversation_id, state)
                self._emit(on_event, request_id, "wait_answer",
                    {"status": "interrupted", "detail": "未识别到检索实体，请确认/补充实体",
                     "entity_list": [], "message": "请提供要查询的实体（如设备/部件名称）"})
                return self._snapshot(state)

        # 3) 图谱检索
        triples = state.get(_ST["triples"])
        if triples is None:
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "running", "detail": "图谱检索中", "log": "RetrievalService.kg_search"})
            triples = self._kg_retrieve(entities or [], knowledge_id)
            state[_ST["triples"]] = triples
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "done", "detail": f"图谱检索完成，命中 {len(triples)} 条三元组",
                 "log": f"kg triples: {len(triples)}"})

        # 4) 向量检索
        chunks = state.get(_ST["chunks"])
        if chunks is None:
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "running", "detail": "向量检索中", "log": "RetrievalService.vector_search"})
            chunks = self._vector_retrieve(question, entities or [], knowledge_id)
            state[_ST["chunks"]] = chunks
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "done", "detail": f"向量检索完成，命中 {len(chunks)} 个文档片段",
                 "log": f"vector chunks: {len(chunks)}"})

        # 5) 重排
        reranked = state.get(_ST["reranked"])
        if reranked is None:
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "running", "detail": "结果重排中", "log": "RetrievalService.rerank"})
            reranked = self._rerank(question, triples or [], chunks or [])
            state[_ST["reranked"]] = reranked
            self._emit(on_event, request_id, "knowledge_acquire_status",
                {"status": "done", "detail": f"重排完成，保留 {len(reranked)} 条证据",
                 "log": f"rerank: {len(reranked)}"})

        # 6) 上下文拼装
        context = state.get(_ST["context"])
        if context is None:
            self._emit(on_event, request_id, "doc_extract_status",
                {"status": "running", "detail": "上下文拼装中", "log": "AnswerService.build_context"})
            history = self._conversation.get_history(conversation_id, max_rounds=6)
            context = self._answer.build_context(
                kg_triples=triples or [],
                doc_chunks=chunks or [],
                conversation_history=self._conversation.flatten_history(history),
            )
            state[_ST["context"]] = context
            self._emit(on_event, request_id, "doc_extract_status",
                {"status": "done", "detail": "上下文拼装完成", "log": f"context chars: {len(context)}"})

        # 7) 生成
        answer = state.get(_ST["answer"])
        if answer is None:
            self._emit(on_event, request_id, "thinking_finished",
                {"status": "done", "detail": "思考完成，开始生成答案"})
            answer = self._generate_answer(conversation_id, request_id, state, context, on_event)
            state[_ST["answer"]] = answer

        state[_ST["status"]] = "finished"
        state[_ST["finished"]] = True
        self._emit(on_event, request_id, "finished",
            {"status": "finished", "detail": "问答流程完成", "message": "答案生成完毕"})
        return self._snapshot(state)

    def _generate_answer(
        self,
        conversation_id: str,
        request_id: str,
        state: dict[str, Any],
        context: str,
        on_event: Callable[[dict[str, Any]], None] | None,
    ) -> str:
        """生成阶段：LLM 流式生成答案，回调 answer_stream 事件；支持 stop 中断。"""
        question = state[_ST["question"]]
        knowledge_id = state[_ST["knowledge_id"]]
        seq = 0
        chunks: list[str] = []
        stopped = False

        def _on_token(token: str) -> None:
            nonlocal seq, stopped
            if state.get(_ST["stopped"]):
                stopped = True
                return
            seq += 1
            chunks.append(token)
            if on_event is not None:
                on_event(self._envelope(
                    request_id, "answer_stream",
                    AnswerStreamData(sequence=seq, content=token, is_last=False).model_dump(),
                ))

        self._answer.generate(context, question, knowledge_id, on_token=_on_token)
        if stopped or state.get(_ST["stopped"]):
            self._emit(on_event, request_id, "skip_output", {"status": "stopped", "detail": "已停止生成"})
            state[_ST["status"]] = "stopped"
            return "".join(chunks)
        if on_event is not None:
            on_event(self._envelope(
                request_id, "answer_stream",
                AnswerStreamData(sequence=seq + 1, content="", is_last=True).model_dump(),
            ))
        return "".join(chunks)

    # ===================== 各节点实现 ======================
    def _extract_entities(self, question: str, intent: dict[str, Any] | None) -> list[str]:
        """实体抽取：正则抽取候选 + 停用词过滤 + 意图过滤。返回实体名列表。"""
        candidates = _ENTITY_RE.findall(question)
        candidates = [c for c in candidates if c not in _STOPWORDS and len(c) >= 2]
        if intent and intent.get("intent_code") in (IntentCode.CHITCHAT.value, IntentCode.MANAGEMENT_PROCESS.value):
            return []
        # 去重保序（剔除互相包含的候选）
        seen: list[str] = []
        for c in candidates:
            if c not in seen and not any(c in s or s in c for s in seen):
                seen.append(c)
        return seen[:5]

    def _kg_retrieve(self, entities: list[str], knowledge_id: int | str | None) -> list[dict[str, Any]]:
        """图谱检索：RetrievalService.kg_search(entities, depth=2, top_k=20)。"""
        if not entities:
            return []
        try:
            result = self._get_retrieval().kg_search(entities, depth=2, top_k=20)
        except Exception as exc:  # noqa: BLE001 - 检索失败降级为空
            logger.warning("图谱检索失败，降级为空: %s", exc)
            return []
        return list(result.get("triples") or [])

    def _vector_retrieve(
        self,
        question: str,
        entities: list[str],
        knowledge_id: int | str | None,
    ) -> list[dict[str, Any]]:
        """向量检索：RetrievalService.vector_search(question, entity_list, top_k=10)。"""
        try:
            result = self._get_retrieval().vector_search(question, entity_list=entities or None, top_k=10)
        except Exception as exc:  # noqa: BLE001 - 检索失败降级为空
            logger.warning("向量检索失败，降级为空: %s", exc)
            return []
        return list(result.get("chunks") or [])

    def _rerank(
        self,
        question: str,
        triples: list[dict[str, Any]],
        chunks: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """重排：合并图谱三元组与文档片段，RetrievalService.rerank 打分，返回证据列表。"""
        documents: list[str] = []
        for t in triples[:20]:
            documents.append(f"{t.get('from', '?')} -> {t.get('relation', '?')} -> {t.get('to', '?')}")
        for c in chunks[:20]:
            documents.append(c.get("content") or "")
        if not documents:
            return []
        try:
            result = self._get_retrieval().rerank(question, documents, top_k=10)
        except Exception as exc:  # noqa: BLE001 - 重排失败按原始顺序截断
            logger.warning("重排失败，按原始顺序截断: %s", exc)
            return [
                {"index": i, "text": doc, "score": 0.0, "source": "graph" if i < len(triples) else "vector"}
                for i, doc in enumerate(documents[:10])
            ]
        reranked: list[dict[str, Any]] = []
        for item in result.get("results") or []:
            idx = int(item.get("index") or 0)
            if idx < 0 or idx >= len(documents):
                continue
            source = "graph" if idx < len(triples) else "vector"
            reranked.append({
                "index": idx,
                "text": item.get("text") or documents[idx],
                "score": item.get("score") or 0.0,
                "source": source,
            })
        return reranked[:10]

    # ===================== 状态/检查点 ======================
    def _get_or_create_state(self, conversation_id: str) -> dict[str, Any]:
        state = self._instances.get(conversation_id)
        if state is None:
            state = self._load_checkpoint(conversation_id)
            if state is None:
                state = self._new_state(conversation_id)
            self._instances[conversation_id] = state
        return state

    def _new_state(self, conversation_id: str) -> dict[str, Any]:
        return {
            "conversation_id": conversation_id,
            "created_at": now_ms(),
            "updated_at": now_ms(),
            "status": "idle",
        }

    def _checkpoint(self, conversation_id: str, state: dict[str, Any]) -> None:
        """持久化检查点：优先 Redis（REDIS_KEY.thinking_status），失败回退内存。

        TODO(langgraph): 替换为 langgraph 的 checkpointer（SqliteSaver/RedisSaver）。
        """
        state["updated_at"] = now_ms()
        redis = get_redis()
        if redis is not None:
            try:
                redis.setex(
                    REDIS_KEY["thinking_status"].format(conversation_id=conversation_id),
                    7 * 24 * 3600,
                    json.dumps(state, ensure_ascii=False, default=str),
                )
            except Exception as exc:  # noqa: BLE001 - 检查点写入失败不影响主流程
                logger.warning("检查点写入 Redis 失败: %s", exc)

    def _load_checkpoint(self, conversation_id: str) -> dict[str, Any] | None:
        redis = get_redis()
        if redis is not None:
            try:
                raw = redis.get(REDIS_KEY["thinking_status"].format(conversation_id=conversation_id))
                if raw:
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        return data
            except Exception as exc:  # noqa: BLE001
                logger.warning("检查点读取 Redis 失败: %s", exc)
        return None

    def _snapshot(self, state: dict[str, Any]) -> dict[str, Any]:
        return dict(state)

    # ===================== 事件 ======================
    def _emit(
        self,
        on_event: Callable[[dict[str, Any]], None] | None,
        request_id: str,
        msg_type: str,
        data: dict[str, Any] | None,
    ) -> None:
        """构造 WsEnvelope 同构 dict 并回调；回调异常不影响主流程。

        状态类消息（以 _status 结尾 / wait_answer / thinking_finished / error /
        skip_output / finished）的 data 对齐 StageStatusData 字段结构。
        """
        if on_event is None:
            return
        payload = data
        if data is not None and msg_type.endswith("_status") or msg_type in (
            "wait_answer", "thinking_finished", "error", "skip_output", "finished",
        ):
            payload = StageStatusData(**data).model_dump()
        envelope = self._envelope(request_id, msg_type, payload)
        try:
            on_event(envelope)
        except Exception as exc:  # noqa: BLE001
            logger.warning("WS 事件回调失败: %s", exc)

    def _envelope(
        self,
        request_id: str,
        msg_type: str,
        data: Any,
    ) -> dict[str, Any]:
        """构造 WsEnvelope 信封（与 app/schemas/chat.py WsEnvelope 对齐）。"""
        return WsEnvelope(
            type=msg_type,
            request_id=request_id,
            connection_id=None,
            timestamp=now_ms(),
            data=data,
        ).model_dump()

    # ===================== 依赖 ======================
    def _get_retrieval(self) -> Any:
        """懒加载 RetrievalService（from app.services.retrieval_service import RetrievalService）。

        导入失败（未实现/依赖缺失）时抛 SmartAskError，由调用方注入兜底。
        """
        if self._retrieval is not None:
            return self._retrieval
        try:
            from app.services.retrieval_service import RetrievalService
            self._retrieval = RetrievalService()
        except Exception as exc:  # noqa: BLE001
            raise SmartAskError(ErrorCode.INTERNAL_ERROR, f"检索服务不可用：{exc}") from exc
        return self._retrieval
