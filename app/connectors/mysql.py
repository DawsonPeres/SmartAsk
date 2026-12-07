"""MySQL 连接层：SQLAlchemy 2.0 engine 与 session 工厂。"""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """ORM 模型基类，所有 SQLAlchemy 模型均继承自此处。"""


engine: Engine = create_engine(
    settings.mysql_url,
    pool_pre_ping=True,
    pool_recycle=3600,  # 防止 MySQL 8h 空闲断开
    pool_size=10,
    max_overflow=20,
    echo=False,
)


SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖生成器：请求期间提供会话，结束后关闭。

    用法：在路由中通过 Depends(get_db) 注入 Session。
    """
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
