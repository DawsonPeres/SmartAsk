"""意图路由：/microapp/api/intent 系列。

服务契约：IntentService（intent_service.IntentService，无参构造，返回 dict/list）：
    list() -> list[dict]（含 intent_code/intent_name）
"""
from __future__ import annotations

from fastapi import APIRouter

from app.core.response import ApiResponse
from app.schemas.conversation import IntentResp
from app.services.intent_service import IntentService

router = APIRouter(prefix="/microapp/api/intent", tags=["意图识别"])


@router.get("/list", response_model=ApiResponse[list[IntentResp]])
def list_intents() -> ApiResponse[list[IntentResp]]:
    """意图列表。"""
    data = IntentService().list()
    items = [
        IntentResp(intent_code=d.get("intent_code", ""), intent_name=d.get("intent_name", ""))
        for d in data
    ]
    return ApiResponse.ok(items)
