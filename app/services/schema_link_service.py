"""图谱 Schema 链路服务：链路列表 / 链路详情（含各概念及其属性）。

链路（GraphSchemaLink）是一组有序概念，供抽取规则配置时先选链路、
再为链路上各概念/属性维护抽取规则使用。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.connectors.mysql import SessionLocal
from app.core.exceptions import InvalidParamsError, NotFoundError
from app.core.logging import get_logger
from app.models.graph_schema import GraphEntityType, GraphSchemaLink

logger = get_logger("services.schema_link")


class SchemaLinkService:
    """图谱 Schema 链路服务（无参构造，内部 SessionLocal() 自取会话）。"""

    # ---------------- 链路查询 ----------------

    def list_links(self) -> dict[str, Any]:
        """查询全部启用链路（is_deleted=0, status=1）。

        返回 {"links": [链路 dict（含 link_order 概念编码列表）]}。
        """
        with SessionLocal() as db:
            rows = db.scalars(
                select(GraphSchemaLink).where(
                    GraphSchemaLink.is_deleted == 0,
                    GraphSchemaLink.status == 1,
                ).order_by(GraphSchemaLink.id.asc()),
            ).all()
        return {"links": [self._link_to_dict(l) for l in rows]}

    def get_link_detail(self, link_code: str) -> dict[str, Any]:
        """查询链路详情：链路信息 + 有序概念列表（每个概念含其属性定义）。

        返回 {
            "link": 链路 dict,
            "concepts": [{"type_code","type_name","attributes":[...]}, ...]
        }（concepts 按 link_order 顺序；不存在抛 NotFoundError）。
        """
        code = str(link_code or "").strip()
        if not code:
            raise InvalidParamsError("link_code 不能为空")
        with SessionLocal() as db:
            link = self._get_link(db, code)
            order = link.link_order or []
            concepts: list[dict[str, Any]] = []
            for type_code in order:
                entity = db.scalar(
                    select(GraphEntityType).where(
                        GraphEntityType.type_code == type_code,
                        GraphEntityType.is_deleted == 0,
                    ),
                )
                if entity is None:
                    logger.warning("链路概念不存在: %s（链路 %s）", type_code, code)
                    continue
                concepts.append(self._concept_to_dict(entity))
        return {"link": self._link_to_dict(link), "concepts": concepts}

    # ---------------- 链路管理（创建/更新/删除，供维护用） ----------------

    def create_link(
        self,
        link_code: str,
        link_name: str,
        link_order: list[str],
        description: str | None = None,
    ) -> dict[str, Any]:
        """创建链路。link_code 已存在抛 InvalidParamsError；
        link_order 中的概念编码必须都存在（且未逻辑删除）。

        返回链路 dict。
        """
        code = str(link_code or "").strip()
        name = str(link_name or "").strip()
        if not code:
            raise InvalidParamsError("link_code 不能为空")
        if not name:
            raise InvalidParamsError("link_name 不能为空")
        if not link_order:
            raise InvalidParamsError("link_order 不能为空")
        with SessionLocal() as db:
            exist = db.scalar(
                select(GraphSchemaLink).where(GraphSchemaLink.link_code == code),
            )
            if exist is not None:
                raise InvalidParamsError(f"链路编码已存在: {code}")
            order = self._validate_concept_codes(db, link_order)
            link = GraphSchemaLink(
                link_code=code,
                link_name=name,
                description=description,
                link_order=order,
                status=1,
            )
            db.add(link)
            db.commit()
            db.refresh(link)
        return self._link_to_dict(link)

    def update_link(
        self,
        link_code: str,
        link_name: str | None = None,
        link_order: list[str] | None = None,
        description: str | None = None,
        status: int | None = None,
    ) -> dict[str, Any]:
        """更新链路（字段均可选）。不存在抛 NotFoundError；
        link_order 中的概念编码必须都存在（且未逻辑删除）。

        返回更新后的链路 dict。
        """
        code = str(link_code or "").strip()
        if not code:
            raise InvalidParamsError("link_code 不能为空")
        with SessionLocal() as db:
            link = self._get_link(db, code)
            if link_name is not None:
                value = str(link_name).strip()
                if not value:
                    raise InvalidParamsError("link_name 不能为空")
                link.link_name = value
            if link_order is not None:
                if not link_order:
                    raise InvalidParamsError("link_order 不能为空")
                link.link_order = self._validate_concept_codes(db, link_order)
            if description is not None:
                link.description = description
            if status is not None:
                if int(status) not in (0, 1):
                    raise InvalidParamsError("status 只能为 0 或 1")
                link.status = int(status)
            db.commit()
            db.refresh(link)
        return self._link_to_dict(link)

    def delete_link(self, link_code: str) -> dict[str, Any]:
        """删除链路（逻辑删除）。返回 {"deleted": True, "link_code": code}。"""
        code = str(link_code or "").strip()
        if not code:
            raise InvalidParamsError("link_code 不能为空")
        with SessionLocal() as db:
            link = self._get_link(db, code)
            link.is_deleted = 1
            link.status = 0
            db.commit()
        return {"deleted": True, "link_code": code}

    # ---------------- 内部辅助 ----------------

    def _get_link(self, db: Any, code: str) -> GraphSchemaLink:
        """按 link_code 查询未逻辑删除的链路，不存在抛 NotFoundError。"""
        link = db.scalar(
            select(GraphSchemaLink).where(
                GraphSchemaLink.link_code == code,
                GraphSchemaLink.is_deleted == 0,
            ),
        )
        if link is None:
            raise NotFoundError(f"链路不存在: {code}")
        return link

    def _validate_concept_codes(self, db: Any, link_order: list[str]) -> list[str]:
        """校验链路概念编码都存在且未逻辑删除，去重后返回清洗后的编码列表。

        任一编码不存在抛 InvalidParamsError（带具体缺失编码提示）。
        """
        order = []
        seen: set[str] = set()
        for raw in link_order:
            code = str(raw or "").strip()
            if not code:
                continue
            if code in seen:
                continue
            entity = db.scalar(
                select(GraphEntityType).where(
                    GraphEntityType.type_code == code,
                    GraphEntityType.is_deleted == 0,
                ),
            )
            if entity is None:
                raise InvalidParamsError(f"链路概念不存在或已停用: {code}")
            seen.add(code)
            order.append(code)
        if not order:
            raise InvalidParamsError("link_order 不能为空")
        return order

    def _link_to_dict(self, link: GraphSchemaLink) -> dict[str, Any]:
        """链路 ORM -> dict。"""
        return {
            "link_id": link.id,
            "link_code": link.link_code,
            "link_name": link.link_name,
            "description": link.description,
            "link_order": link.link_order or [],
            "status": link.status,
            "create_at": link.create_at,
            "update_at": link.update_at,
        }

    def _concept_to_dict(self, entity: GraphEntityType) -> dict[str, Any]:
        """概念 ORM -> dict（含属性定义）。"""
        attrs = entity.attributes if isinstance(entity.attributes, list) else list(entity.attributes or [])
        return {
            "type_code": entity.type_code,
            "type_name": entity.type_name,
            "description": entity.description,
            "attributes": attrs,
        }


schema_link_service: SchemaLinkService = SchemaLinkService()
