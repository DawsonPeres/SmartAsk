"""API 路由聚合：全部业务域路由统一出口。

导入顺序注意：
- 具体路径路由（/knowledge/file/{file_id} 等）先注册，
- 兜底/前缀路由（/knowledge/directory 等）后注册，避免路径冲突。
"""
from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import auth, chat_ws, conversation, csv_export, cut, directory, document, extraction, file, graph, intent, neo4j_graph, process, rule, schema_manage

api_router: APIRouter = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(directory.router)
api_router.include_router(file.router)
api_router.include_router(document.router)
api_router.include_router(cut.router)
api_router.include_router(extraction.router)
api_router.include_router(graph.router)
api_router.include_router(neo4j_graph.router)
api_router.include_router(schema_manage.router)
api_router.include_router(csv_export.router)
api_router.include_router(conversation.router)
api_router.include_router(intent.router)
api_router.include_router(rule.router)
api_router.include_router(process.router)
api_router.include_router(chat_ws.router)

__all__ = ["api_router"]
