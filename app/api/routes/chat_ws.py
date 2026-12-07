"""WebSocket 问答路由：/microapp/api/qa_agent/v1/chat/ws/{conversation_id}。

协议（对齐 core.constants.WS_CLIENT_TYPES / WS_SERVER_TYPES 与 schemas/chat.WsEnvelope）：

客户端 -> 服务端（4 种）：
    chat_send      {"type":"chat_send","request_id":"...","data":{"content":"...","knowledge_id":null,"intent_code":null}}
    chat_stop      {"type":"chat_stop","data":{}}
    intent_confirm {"type":"intent_confirm","data":{"intent_code":"...","supplement":"...","intent_problems":[]}}
    entity_confirm {"type":"entity_confirm","data":{"entity":"...","supplement":"..."}}

服务端 -> 客户端（11 种推送，对齐 WS_SERVER_TYPES）：
    connect_success / intent_recognition_status / entity_alignment_status /
    knowledge_acquire_status / doc_extract_status / summary_output_status /
    thinking_finished / answer_stream / wait_answer / skip_output / error / finished

服务契约（QaWorkflow，qa_workflow.QaWorkflow，无参构造）：
    run_stream(conversation_id, request_id, question, knowledge_id,
               on_event: Callable[[dict], None]) -> dict
        on_event 回调 WsEnvelope 同构 dict {type, request_id, connection_id, timestamp, data}
    resume(conversation_id, request_id, command_data: dict) -> dict
        command_data 形如 {"action": "intent_confirm"|"entity_confirm", "intent_code"|"entity": ..., "supplement": ...}
    stop(conversation_id) -> bool

幂等：
    - chat_send 先以 request_id 在 Redis 做幂等（key: qa:request:idempotent:{request_id}）
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from redis import Redis

from app.connectors.redis import get_redis
from app.core.constants import REDIS_KEY, WS_CLIENT_TYPES, WS_SERVER_TYPES
from app.core.exceptions import SmartAskError
from app.core.logging import get_logger
from app.schemas.chat import (
    ChatSendReq,
    EntityConfirmReq,
    IntentConfirmReq,
    WsEnvelope,
)
from app.services.qa_workflow import QaWorkflow

logger: logging.Logger = get_logger("api.chat_ws")

router = APIRouter()


def _now_ms() -> int:
    """当前毫秒时间戳。"""
    import time
    return int(time.time() * 1000)


def _to_envelope(ws_dict: dict) -> WsEnvelope:
    """将 QaWorkflow on_event 回调的同构 dict 转 WsEnvelope 并校验 type。"""
    msg_type = ws_dict.get("type", "")
    if msg_type not in WS_SERVER_TYPES:
        raise ValueError(f"非法服务端消息类型: {msg_type}")
    return WsEnvelope(
        type=msg_type,
        request_id=ws_dict.get("request_id"),
        connection_id=ws_dict.get("connection_id"),
        timestamp=ws_dict.get("timestamp") or _now_ms(),
        data=ws_dict.get("data"),
    )


async def _push(websocket: WebSocket, envelope: WsEnvelope) -> None:
    """向客户端推送一个信封。"""
    await websocket.send_json(envelope.model_dump(exclude_none=True))


async def _run_chat(
    websocket: WebSocket,
    redis: Redis | None,
    conversation_id: str,
    request_id: str | None,
    req: ChatSendReq,
) -> None:
    """chat_send 处理：幂等 -> 在线程中启动 QaWorkflow.run_stream（同步），事件线程安全推送。"""
    # 1. 幂等：同一 request_id 只处理一次
    if request_id:
        idem_key = REDIS_KEY["idempotent"].format(request_id=request_id)
        if redis is not None:
            try:
                if not redis.set(idem_key, "1", ex=3600, nx=True):
                    logger.info("幂等命中，忽略重复请求 request_id=%s", request_id)
                    return
            except Exception as exc:  # noqa: BLE001 - Redis 降级：不阻断主流程
                logger.warning("Redis 幂等检查失败，跳过: %s", exc)

    # 2. 启动问答工作流（同步实现），在线程池执行避免阻塞 WS 事件循环；
    #    on_event 回调在工作流线程触发，通过 loop.call_soon_threadsafe 调度推送
    loop = asyncio.get_running_loop()

    def on_event(ws_dict: dict) -> None:
        """工作流线程回调：转 WsEnvelope 后调度到事件循环推送。"""
        try:
            envelope = _to_envelope(ws_dict)
        except Exception as exc:  # noqa: BLE001 - 非法类型不阻断流程
            logger.warning("on_event 信封校验失败（忽略）: %s", exc)
            return
        loop.call_soon_threadsafe(
            lambda: asyncio.create_task(_push(websocket, envelope)),
        )

    await asyncio.to_thread(
        QaWorkflow().run_stream,
        conversation_id=conversation_id,
        request_id=request_id or "",
        question=req.content,
        knowledge_id=req.knowledge_id,
        on_event=on_event,
    )


@router.websocket("/microapp/api/qa_agent/v1/chat/ws/{conversation_id}")
async def chat_ws(
    websocket: WebSocket,
    conversation_id: str,
    redis: Redis | None = Depends(get_redis),
) -> None:
    """问答 WebSocket 主入口。"""
    await websocket.accept()

    # connect_success：握手成功推送
    await _push(
        websocket,
        WsEnvelope(
            type="connect_success",
            timestamp=_now_ms(),
            data={"conversation_id": conversation_id, "connection_id": websocket.headers.get("sec-websocket-key", "")},
        ),
    )

    pending_tasks: set[asyncio.Task[None]] = set()
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                envelope = WsEnvelope.model_validate_json(raw)
            except Exception as exc:  # noqa: BLE001
                await _push(websocket, WsEnvelope(type="error", timestamp=_now_ms(), data={"message": f"消息格式非法: {exc}"}))
                continue
            if envelope.type not in WS_CLIENT_TYPES:
                await _push(
                    websocket,
                    WsEnvelope(type="error", timestamp=_now_ms(), request_id=envelope.request_id,
                               data={"message": f"未知消息类型: {envelope.type}"}),
                )
                continue

            try:
                if envelope.type == "chat_send":
                    req = ChatSendReq.model_validate(envelope.data or {})
                    task = asyncio.create_task(
                        _run_chat(websocket, redis, conversation_id, envelope.request_id, req)
                    )
                    pending_tasks.add(task)
                    task.add_done_callback(pending_tasks.discard)
                elif envelope.type == "chat_stop":
                    QaWorkflow().stop(conversation_id)
                    # 取消尚未完成的本会话任务
                    for t in list(pending_tasks):
                        t.cancel()
                elif envelope.type in ("intent_confirm", "entity_confirm"):
                    # intent_confirm / entity_confirm 统一走 QaWorkflow.resume 恢复中断的工作流
                    data = envelope.data or {}
                    if envelope.type == "intent_confirm":
                        req = IntentConfirmReq.model_validate(data)
                        command_data = {
                            "action": "intent_confirm",
                            "intent_code": req.intent_code,
                            "supplement": req.supplement,
                            "intent_problems": req.intent_problems,
                        }
                    else:
                        req = EntityConfirmReq.model_validate(data)
                        command_data = {
                            "action": "entity_confirm",
                            "entity": req.entity,
                            "supplement": req.supplement,
                        }

                    loop = asyncio.get_running_loop()

                    def on_event(ws_dict: dict) -> None:
                        try:
                            envelope_out = _to_envelope(ws_dict)
                        except Exception as exc:  # noqa: BLE001
                            logger.warning("on_event 信封校验失败（忽略）: %s", exc)
                            return
                        loop.call_soon_threadsafe(
                            lambda: asyncio.create_task(_push(websocket, envelope_out)),
                        )

                    await asyncio.to_thread(
                        QaWorkflow().resume,
                        conversation_id=conversation_id,
                        request_id=envelope.request_id or "",
                        command_data=command_data,
                    )
            except SmartAskError as exc:
                await _push(
                    websocket,
                    WsEnvelope(type="error", timestamp=_now_ms(), request_id=envelope.request_id,
                               data={"message": exc.detail, "code": exc.error_code}),
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("WS 消息处理失败 type=%s", envelope.type)
                await _push(
                    websocket,
                    WsEnvelope(type="error", timestamp=_now_ms(), request_id=envelope.request_id,
                               data={"message": f"内部错误: {exc}"}),
                )
    except WebSocketDisconnect:
        logger.info("WS 断开 conversation_id=%s", conversation_id)
    finally:
        for t in list(pending_tasks):
            t.cancel()