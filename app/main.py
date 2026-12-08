"""SmartAsk 应用入口：装配 FastAPI、路由、生命周期。"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import api_router
from app.core.config import PROJECT_ROOT, settings
from app.core.exceptions import SmartAskError
from app.core.logging import configure_logging, get_logger

logger = get_logger("main")


def create_app() -> FastAPI:
    """创建 FastAPI 应用。"""
    configure_logging(settings.log_level)
    app = FastAPI(
        title=settings.app_title,
        description="SmartAsk 智能问答与知识图谱平台",
        version="0.1.0",
    )

    # 注册业务异常处理：SmartAskError → 对应错误码
    @app.exception_handler(SmartAskError)
    async def handle_smartask_error(_: Request, exc: SmartAskError) -> JSONResponse:
        """统一异常响应 {code, data, message}。"""
        return JSONResponse(
            status_code=200,
            content={"code": exc.error_code, "data": None, "message": exc.detail},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        """兜底异常处理。"""
        logger.error("未处理异常: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"code": 10003, "data": None, "message": "服务内部错误"},
        )

    # 挂载上传文件静态访问：/static/upload/<object_name>
    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static/upload", StaticFiles(directory=upload_dir), name="upload")

    app.include_router(api_router)

    @app.get("/")
    async def root() -> dict:
        """根路径探活。"""
        return {"code": 0, "data": {"title": settings.app_title, "status": "ok"}, "message": "success"}

    @app.get("/api/v1/healthz")
    async def healthz() -> dict:
        """健康检查。"""
        return {"code": 0, "data": {"status": "ok"}, "message": "success"}

    @app.get("/api/v1/config-check")
    async def config_check() -> dict:
        """配置生效检查（不返回密钥）：确认 .env 修改是否已加载生效。

        修改 .env 后需重启后端进程才会生效。
        """
        return {
            "code": 0,
            "data": {
                "app_port": settings.app_port,
                "mysql_url_host": settings.mysql_url.split("@")[-1] if "@" in settings.mysql_url else settings.mysql_url,
                "redis_url": settings.redis_url,
                "neo4j_uri": settings.neo4j_uri,
                "neo4j_database": settings.neo4j_database,
                "milvus_uri": settings.milvus_uri,
                "milvus_collection": settings.milvus_collection,
                "llm_model": settings.llm_model,
                "llm_base_url": settings.llm_base_url,
                "embedding_model": settings.embedding_model,
                "embedding_base_url": settings.embedding_base_url,
                "mineru_base_url": settings.mineru_base_url,
                "upload_dir": settings.upload_dir,
                "note": "修改 .env 后需重启后端进程才会生效",
            },
            "message": "success",
        }

    return app


app = create_app()


def main() -> None:
    """本地启动入口：python -m app.main。"""
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=False,
    )


if __name__ == "__main__":
    main()