"""SmartAsk 系统配置：从 .env 读取全部连接参数与运行参数。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# 项目根目录（app/core/config.py -> 上两级）
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """应用配置。所有键名与 .env.example 一致。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ===================== 服务 =====================
    app_title: str = Field(default="SmartAsk 智能问答与知识图谱平台")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=10086)
    log_level: str = Field(default="INFO")

    # ===================== MySQL =====================
    mysql_url: str = Field(default="mysql+pymysql://root:123456@127.0.0.1:3306/kg_rag?charset=utf8mb4")

    # ===================== Redis =====================
    redis_url: str = Field(default="redis://127.0.0.1:6379/0")

    # ===================== 本地文件存储（替代 MinIO） =====================
    upload_dir: str = Field(
        default=str(PROJECT_ROOT / "upload"),
        description="本地文件存储目录（upload/，已 gitignore）",
    )
    # 存储后端：local（本地 upload/）或 minio（MinIO 对象存储）；通过环境变量无痛切换
    storage_backend: str = Field(
        default="local",
        description="存储后端 local-本地文件 minio-MinIO对象存储",
    )

    def model_post_init(self, __context: object) -> None:
        """将相对 upload_dir 解析为基于项目根目录的绝对路径。"""
        raw = str(self.upload_dir or "").strip() or str(PROJECT_ROOT / "upload")
        path = Path(raw)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        self.upload_dir = str(path.resolve())

    # ===================== Neo4j =====================
    neo4j_uri: str = Field(default="bolt://127.0.0.1:7687")
    neo4j_username: str = Field(default="neo4j")
    neo4j_password: str = Field(default="12345678")
    neo4j_database: str = Field(default="neo4j")
    neo4j_write_enabled: bool = Field(default=True)

    # ===================== Milvus =====================
    milvus_uri: str = Field(default="http://127.0.0.1:19530")
    milvus_collection: str = Field(default="smartask_docs")

    # ===================== LLM =====================
    llm_api_key: str = Field(default="sk-ANe8B17yIr7k6SlpppcsDbvjHDnK4d9e5e9eGr32O3IbZypY")
    llm_base_url: str = Field(default="https://halocl.halosee.com/v1")
    llm_model: str = Field(default="deepseek-v4-1-flash")
    llm_timeout_seconds: int = Field(default=180)

    # ===================== Embedding（独立配置，缺省复用 LLM） =====================
    embedding_model: str = Field(default="BAAI/bge-m3")
    embedding_base_url: str = Field(default="http://127.0.0.1:7997")
    embedding_api_key: str = Field(default="dummy")

    # ===================== MinerU =====================
    # mode=official: 使用 MinerU 官方免费 API（https://mineru.net/apiManage/docs）
    # mode=local: 使用自建 MinerU 服务（默认废弃）
    mineru_base_url: str = Field(default="https://mineru.net")
    mineru_api_key: str = Field(default="sk-k1frwzy8V8pawDBgHFlKNMSR0LGh6ip5bgbVmLyyyLpdiFQ6")
    mineru_mode: str = Field(default="official")
    mineru_timeout: int = Field(default=600)
    mineru_model_version: str = Field(default="vlm")
    # 以下两项仅 local 模式使用
    mineru_backend: str = Field(default="hybrid-engine")
    mineru_effort: str = Field(default="medium")

    # ===================== 任务 =====================
    task_queue_concurrency: int = Field(default=4)
    llm_retry_max: int = Field(default=3)
    llm_retry_base_seconds: int = Field(default=5)

    # ===================== 会话/缓存 =====================
    thinking_expire_seconds: int = Field(default=7 * 24 * 3600)
    idempotent_expire_seconds: int = Field(default=24 * 3600)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """单例 settings。"""
    return Settings()


settings: Settings = get_settings()