"""Neo4j 连接层：图数据库客户端懒加载单例，操作失败抛 Neo4jError。"""
from __future__ import annotations

import logging
from typing import Any

from neo4j import Driver, GraphDatabase

from app.core.config import settings
from app.core.exceptions import Neo4jError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.neo4j")

_driver: Driver | None = None


class Neo4jClient:
    """Neo4j 图数据库操作封装（懒加载单例）。"""

    def __init__(self) -> None:
        self._driver: Driver | None = None

    def _get_driver(self) -> Driver:
        """懒加载并返回 Neo4j driver 单例。"""
        if self._driver is None:
            try:
                self._driver = GraphDatabase.driver(
                    settings.neo4j_uri,
                    auth=(settings.neo4j_username, settings.neo4j_password),
                    # 关闭 WARNING 级通知（如「关系类型不存在」等噪音），
                    # 避免空库/首次运行时刷屏日志；错误仍会抛出。
                    notifications_min_severity="OFF",
                )
            except Exception as exc:
                logger.error("Neo4j driver 创建失败: %s", exc)
                raise Neo4jError(f"Neo4j driver 创建失败: {exc}") from exc
        return self._driver

    def execute_read(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """执行只读 Cypher 查询，返回记录字典列表。"""
        driver = self._get_driver()
        try:
            with driver.session(database=settings.neo4j_database) as session:
                result = session.run(cypher, **(params or {}))
                return [record.data() for record in result]
        except Neo4jError:
            raise
        except Exception as exc:
            logger.error("Neo4j 读操作失败: %s", exc)
            raise Neo4jError(f"Neo4j 读操作失败: {exc}") from exc

    def execute_read_raw(self, cypher: str, params: dict[str, Any] | None = None) -> list[Any]:
        """执行只读 Cypher 查询，返回原始 Record 列表（保留 Node/Relationship 对象）。

        供图谱查询等需要节点标签/elementId/关系端点元数据的场景使用；
        record["node"] 为 neo4j.graph.Node，record["rel"] 为 Relationship。
        """
        driver = self._get_driver()
        try:
            with driver.session(database=settings.neo4j_database) as session:
                result = session.run(cypher, **(params or {}))
                return list(result)
        except Neo4jError:
            raise
        except Exception as exc:
            logger.error("Neo4j 读操作失败（raw）: %s", exc)
            raise Neo4jError(f"Neo4j 读操作失败: {exc}") from exc

    def execute_write(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """执行写 Cypher 查询，返回记录字典列表。

        当 settings.neo4j_write_enabled 为 False 时抛出 Neo4jError("写入已禁用")。
        """
        if not settings.neo4j_write_enabled:
            raise Neo4jError("写入已禁用")
        driver = self._get_driver()
        try:
            with driver.session(database=settings.neo4j_database) as session:
                result = session.run(cypher, **(params or {}))
                return [record.data() for record in result]
        except Neo4jError:
            raise
        except Exception as exc:
            logger.error("Neo4j 写操作失败: %s", exc)
            raise Neo4jError(f"Neo4j 写操作失败: {exc}") from exc

    def verify_connectivity(self) -> None:
        """验证与 Neo4j 服务器的连接，失败抛 Neo4jError。"""
        driver = self._get_driver()
        try:
            driver.verify_connectivity()
        except Exception as exc:
            logger.error("Neo4j 连接验证失败: %s", exc)
            raise Neo4jError(f"Neo4j 连接验证失败: {exc}") from exc

    def close(self) -> None:
        """关闭 driver 并释放连接资源。"""
        if self._driver is not None:
            try:
                self._driver.close()
            except Exception as exc:
                logger.warning("关闭 Neo4j driver 时出错: %s", exc)
            finally:
                self._driver = None


neo4j_client: Neo4jClient = Neo4jClient()
