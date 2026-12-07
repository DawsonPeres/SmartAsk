"""会话路由：/microapp/api/conversation 系列。

服务契约：ConversationService（conversation_service.ConversationService，无参构造，返回 dict）：
    create(user_id: int, knowledge_id=None, first_message=None) -> dict
    list(user_id: int, page=1, page_size=20) -> {"today": [...], "last_7_days": [...], "last_30_days": [...], "earlier": [...], "total"}
    get_messages(conversation_id) -> {"conversation_id", "items": [...], "total"}
    delete(conversation_id) -> bool
    summarize(conversation_id) -> dict
    get_history(conversation_id, max_rounds=10) -> list[dict]
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.response import ApiResponse
from app.schemas.conversation import (
    ConversationCreateReq,
    ConversationListResp,
    ConversationResp,
)
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/microapp/api/conversation", tags=["问答会话"])


@router.post("", response_model=ApiResponse[ConversationResp])
def create_conversation(
    req: ConversationCreateReq,
    user_id: Annotated[int | None, Query(description="用户 ID（无认证体系时前端透传）")] = None,
) -> ApiResponse[ConversationResp]:
    """创建会话。"""
    data = ConversationService().create(
        user_id=user_id or 0,
        knowledge_id=req.knowledge_id,
        first_message=req.first_message,
    )
    return ApiResponse.ok(
        ConversationResp(
            conversation_id=data.get("conversation_id", ""),
            title=data.get("title", ""),
            summary_status=data.get("summary_status", False),
            last_message_time=data.get("last_message_time"),
            message_count=data.get("message_count", 0),
        )
    )


@router.get("", response_model=ApiResponse[ConversationListResp])
def list_conversations(
    user_id: Annotated[int | None, Query(description="用户 ID（无认证体系时前端透传）")] = None,
) -> ApiResponse[ConversationListResp]:
    """会话列表（按时间分组）。"""
    data = ConversationService().list(user_id=user_id or 0)
    return ApiResponse.ok(
        ConversationListResp(
            today=[ConversationResp(**d) for d in data.get("today", [])],
            last_7_days=[ConversationResp(**d) for d in data.get("last_7_days", [])],
            last_30_days=[ConversationResp(**d) for d in data.get("last_30_days", [])],
            earlier=[ConversationResp(**d) for d in data.get("earlier", [])],
        )
    )


@router.get("/{conversation_id}", response_model=ApiResponse[dict])
def get_conversation(
    conversation_id: str,
) -> ApiResponse[dict]:
    """会话详情（含消息列表）。"""
    return ApiResponse.ok(ConversationService().get_messages(conversation_id))


@router.delete("/{conversation_id}", response_model=ApiResponse[dict])
def delete_conversation(
    conversation_id: str,
) -> ApiResponse[dict]:
    """删除会话（逻辑删除）。"""
    ok = ConversationService().delete(conversation_id)
    return ApiResponse.ok({"deleted": ok, "conversation_id": conversation_id})
