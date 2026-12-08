"抽取规则配置化服务：规则模板/规则项 CRUD、按模板加载规则集、xlsx 规则导入。"
from __future__ import annotations

import os
from typing import Any

from sqlalchemy import func, select

from app.connectors.mysql import SessionLocal
from app.core.exceptions import InvalidParamsError, NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.extract_rule import ExtractRuleItem, ExtractRuleTemplate
from app.models.graph_schema import GraphEntityType, GraphSchemaLink

logger = get_logger("services.rule")

# xlsx 列名 -> 模型字段 映射（兼容全角/半角冒号与空格）
XLSX_COLUMN_MAP: dict[str, str] = {
    "抽取要素": "entity_type",
    "名称": "attr_name",
    "抽取规则": "rule_text",
    "新的抽取规则": "new_rule_text",
    "补充抽取规则": "supplement_rule",
    "处理方式": "process_mode",
    "规则类型": "rule_type",
    "案例文本": "sample_text",
    "抽取样例": "sample_text",
}

# 支持的两类模板 sheet 名
XLSX_SHEET_NAMES: tuple[str, ...] = ("案例规则", "安监报规则")


def _normalize_header(text: str | None) -> str:
    """规整表头：去除首尾空白、全角/半角冒号、星号等装饰字符。"""
    if text is None:
        return ""
    cleaned = str(text).strip()
    for ch in (":", "：", "*", "＊", " ", "\t"):
        cleaned = cleaned.replace(ch, "")
    return cleaned.strip()


class RuleService:
    """抽取规则配置化服务（无参构造，内部 SessionLocal() 自取会话）。"""

    # ---------------- 模板 CRUD ----------------

    def list_templates(
        self,
        page: int = 1,
        page_size: int = 20,
        rule_category: str | None = None,
    ) -> dict[str, Any]:
        """分页查询启用中的规则模板（is_deleted=0, status=1），可按规则类别过滤。

        返回 {"items": [RuleTemplateResp 字段 dict], "total", "page", "page_size"}。
        """
        if page < 1 or page_size < 1:
            raise InvalidParamsError("page 与 page_size 必须大于 0")
        if rule_category and rule_category not in ("extract", "cut"):
            raise InvalidParamsError("rule_category 只能为 extract/cut")
        with SessionLocal() as db:
            base_stmt = select(ExtractRuleTemplate).where(
                ExtractRuleTemplate.is_deleted == 0,
                ExtractRuleTemplate.status == 1,
            )
            if rule_category:
                base_stmt = base_stmt.where(ExtractRuleTemplate.rule_category == rule_category)
            total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
            rows = db.scalars(
                base_stmt
                .order_by(ExtractRuleTemplate.create_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size),
            ).all()
        return {
            "items": [self._template_to_dict(t) for t in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def create_template(self, req: Any) -> dict[str, Any]:
        """创建规则模板。template_code 已存在（含逻辑删除）时抛 InvalidParamsError。

        返回模板 dict（含审计字段）。
        """
        code = str((req.template_code or "").strip())
        name = str((req.template_name or "").strip())
        rule_category = str((req.rule_category or "extract")).strip() or "extract"
        if rule_category not in ("extract", "cut"):
            raise InvalidParamsError("rule_category 只能为 extract/cut")
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        if not name:
            raise InvalidParamsError("template_name 不能为空")
        with SessionLocal() as db:
            exist = db.scalar(
                select(ExtractRuleTemplate).where(
                    ExtractRuleTemplate.template_code == code,
                ),
            )
            if exist is not None:
                if exist.is_deleted == 1:
                    # 物理行被逻辑删除：恢复为可用模板（重置审计标记与状态）
                    exist.is_deleted = 0
                    exist.template_name = name
                    exist.rule_category = rule_category
                    exist.description = req.description
                    exist.status = 1
                    exist.version = (exist.version or 1) + 1
                    db.commit()
                    db.refresh(exist)
                    return self._template_to_dict(exist)
                raise InvalidParamsError(f"模板编码已存在: {code}")
            template = ExtractRuleTemplate(
                template_code=code,
                template_name=name,
                rule_category=rule_category,
                description=req.description,
                status=1,
                version=1,
            )
            db.add(template)
            db.commit()
            db.refresh(template)
        return self._template_to_dict(template)

    def update_template(self, code: str, req: Any) -> dict[str, Any]:
        """更新规则模板（template_name/description/status）。不存在抛 NotFoundError。

        返回更新后的模板 dict。
        """
        code = str(code or "").strip()
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        with SessionLocal() as db:
            template = self._get_template(db, code)
            data = req.model_dump(exclude_unset=True) if hasattr(req, "model_dump") else dict(req or {})
            if "template_name" in data and data["template_name"] is not None:
                value = str(data["template_name"]).strip()
                if not value:
                    raise InvalidParamsError("template_name 不能为空")
                template.template_name = value
            if "rule_category" in data and data["rule_category"] is not None:
                value = str(data["rule_category"]).strip()
                if value not in ("extract", "cut"):
                    raise InvalidParamsError("rule_category 只能为 extract/cut")
                template.rule_category = value
            if "description" in data:
                template.description = data["description"]
            if "status" in data and data["status"] is not None:
                if int(data["status"]) not in (0, 1):
                    raise InvalidParamsError("status 只能为 0 或 1")
                template.status = int(data["status"])
            template.version = (template.version or 1) + 1
            db.commit()
            db.refresh(template)
        return self._template_to_dict(template)

    def get_template_detail(self, code: str) -> dict[str, Any]:
        """查询规则模板详情：模板 + 规则项列表。

        返回 {"template": 模板 dict, "items": [规则项 dict]}（items 按 sort_order 升序、
        含 status=0 项；不存在抛 NotFoundError）。
        """
        code = str(code or "").strip()
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        with SessionLocal() as db:
            template = self._get_template(db, code)
            items = self._list_items(db, code, include_disabled=True)
        return {"template": self._template_to_dict(template), "items": items}

    def delete_template(self, code: str) -> dict[str, Any]:
        """删除规则模板（逻辑删除 + 级联逻辑删除全部规则项）。

        返回 {"deleted": True, "template_code": code, "deleted_items": n}。
        """
        code = str(code or "").strip()
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        with SessionLocal() as db:
            template = self._get_template(db, code)
            item_rows = db.scalars(
                select(ExtractRuleItem).where(
                    ExtractRuleItem.template_code == code,
                    ExtractRuleItem.is_deleted == 0,
                ),
            ).all()
            deleted_items = 0
            for item in item_rows:
                item.is_deleted = 1
                deleted_items += 1
            template.is_deleted = 1
            db.commit()
        return {"deleted": True, "template_code": code, "deleted_items": deleted_items}

    # ---------------- 规则项 CRUD ----------------

    def add_item(self, req: Any) -> dict[str, Any]:
        """新增规则项。所属模板必须存在且启用；link_code 存在时校验链路有效；
        entity_type_code 存在时校验 schema 实体有效。

        返回规则项 dict。
        """
        code = str((req.template_code or "").strip())
        entity_type = str((req.entity_type or "").strip())
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        if not entity_type:
            raise InvalidParamsError("entity_type 不能为空")
        with SessionLocal() as db:
            template = self._get_template(db, code)
            if template.status != 1:
                raise InvalidParamsError(f"模板未启用: {code}")
            link_code = str((req.link_code or "")).strip() or None
            link_name = str((req.link_name or "")).strip() or None
            if link_code:
                self._validate_link(db, link_code)
            entity_type_code = str((req.entity_type_code or "")).strip() or None
            if entity_type_code:
                entity_type = self._resolve_entity_type(db, entity_type_code, entity_type)
            rule_type = self._validate_rule_type_value(getattr(req, "rule_type", None))
            item = ExtractRuleItem(
                template_code=code,
                link_code=link_code,
                link_name=link_name,
                entity_type=entity_type,
                entity_type_code=entity_type_code,
                attr_name=req.attr_name,
                rule_text=req.rule_text,
                new_rule_text=req.new_rule_text,
                supplement_rule=req.supplement_rule,
                process_mode=req.process_mode,
                rule_type=rule_type,
                sample_text=req.sample_text,
                sort_order=int(req.sort_order or 0),
                status=1,
            )
            db.add(item)
            db.commit()
            db.refresh(item)
        return self._item_to_dict(item)

    def update_item(self, item_id: int, req: Any) -> dict[str, Any]:
        """更新规则项（字段均可选；sort_order/status 校验范围）。

        返回更新后的规则项 dict。
        """
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            raise InvalidParamsError("item_id 必须是整数") from None
        with SessionLocal() as db:
            item = self._get_item(db, item_id)
            data = req.model_dump(exclude_unset=True) if hasattr(req, "model_dump") else dict(req or {})
            text_fields = (
                "entity_type",
                "attr_name",
                "rule_text",
                "new_rule_text",
                "supplement_rule",
                "process_mode",
                "sample_text",
            )
            for field in text_fields:
                if field in data and data[field] is not None:
                    if field == "entity_type":
                        value = str(data[field]).strip()
                        if not value:
                            raise InvalidParamsError("entity_type 不能为空")
                        item.entity_type = value
                    else:
                        setattr(item, field, data[field])
            if "link_code" in data:
                value = str(data["link_code"] or "").strip() or None
                if value != item.link_code:
                    self._validate_link(db, value) if value else None
                item.link_code = value
            if "link_name" in data:
                value = str(data["link_name"] or "").strip() or None
                item.link_name = value
            if "entity_type_code" in data:
                value = str(data["entity_type_code"] or "").strip() or None
                if value:
                    item.entity_type = self._resolve_entity_type(
                        db, value, item.entity_type,
                    )
                item.entity_type_code = value
            if "entity_type" in data and data["entity_type"] is not None:
                value = str(data["entity_type"]).strip()
                if not value:
                    raise InvalidParamsError("entity_type 不能为空")
                item.entity_type = value
            if "rule_type" in data:
                item.rule_type = self._validate_rule_type_value(data["rule_type"])
            if "sort_order" in data and data["sort_order"] is not None:
                item.sort_order = int(data["sort_order"])
            if "status" in data and data["status"] is not None:
                if int(data["status"]) not in (0, 1):
                    raise InvalidParamsError("status 只能为 0 或 1")
                item.status = int(data["status"])
            db.commit()
            db.refresh(item)
        return self._item_to_dict(item)

    def delete_item(self, item_id: int) -> dict[str, Any]:
        """删除规则项（逻辑删除）。

        返回 {"deleted": True, "item_id": item_id}。
        """
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            raise InvalidParamsError("item_id 必须是整数") from None
        with SessionLocal() as db:
            item = self._get_item(db, item_id)
            item.is_deleted = 1
            db.commit()
        return {"deleted": True, "item_id": item_id}

    # ---------------- 供 prompt_builder 使用的加载 ----------------

    def load_rule_set(self, template_code: str) -> dict[str, Any]:
        """加载启用模板的规则集（供 prompt_builder 使用）。

        返回 {"template": 模板 dict, "items": [规则项 dict]}；
        items 仅含 status=1 且按 sort_order 升序；模板不存在/未启用抛 NotFoundError。
        """
        code = str(template_code or "").strip()
        if not code:
            raise InvalidParamsError("template_code 不能为空")
        with SessionLocal() as db:
            template = self._get_template(db, code)
            if template.status != 1:
                raise NotFoundError(f"模板未启用: {code}")
            items = self._list_items(db, code, include_disabled=False)
        return {"template": self._template_to_dict(template), "items": items}

    # ---------------- xlsx 导入 ----------------

    def import_from_xlsx(self, xlsx_path: str, overwrite: bool = True) -> dict[str, Any]:
        """从 xlsx 规则文件导入规则项，返回 {"template_code","imported_count","skipped_count"}。

        解析 "案例规则" 与 "安监报规则" 两个 sheet（模板编码分别为
        case_rule_template / safety_supervision_rule_template，模板不存在时自动创建）。

        列映射：抽取要素→entity_type、名称→attr_name、抽取规则→rule_text、
        新的抽取规则→new_rule_text、补充抽取规则→supplement_rule、处理方式→process_mode、
        案例文本/抽取样例→sample_text。

        同 template_code 已存在时：overwrite=True 更新匹配行（按 entity_type+attr_name+
        rule_text 匹配）、跳过缺失行；overwrite=False 跳过全部已存在行。
        缺失 openpyxl 时抛 SmartAskError（带安装提示）。
        """
        path = str(xlsx_path or "")
        if not path or not os.path.isfile(path):
            raise InvalidParamsError(f"xlsx 文件不存在: {path}")
        try:
            import openpyxl  # noqa: PLC0415
        except ImportError as exc:
            logger.warning("openpyxl 未安装，无法解析 xlsx: %s", path)
            raise SmartAskError(
                detail="解析 xlsx 需要 openpyxl，请先执行 pip install openpyxl",
            ) from exc

        try:
            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except Exception as exc:
            raise InvalidParamsError(f"xlsx 文件无法解析: {path}") from exc
        try:
            sheet_rows: dict[str, list[dict[str, Any]]] = {}
            # sheet 名可能与配置有空格差异（如"安监报规则 "），用归一化名匹配
            normalized_sheets = {_normalize_header(name): name for name in workbook.sheetnames}
            for sheet_name in XLSX_SHEET_NAMES:
                actual_name = normalized_sheets.get(_normalize_header(sheet_name))
                if actual_name is None:
                    logger.info("sheet 不存在，跳过: %s", sheet_name)
                    continue
                ws = workbook[actual_name]
                rows = list(ws.iter_rows(values_only=True))
                if not rows:
                    continue
                headers = [_normalize_header(h) for h in (rows[0] or [])]
                mapped_headers: list[tuple[str | None, str | None]] = []
                for header in headers:
                    field = XLSX_COLUMN_MAP.get(header)
                    mapped_headers.append((header if field else None, field))
                data_rows: list[dict[str, Any]] = []
                for raw_row in rows[1:]:
                    values = list(raw_row or [])
                    row_dict: dict[str, Any] = {}
                    for index, (header, field) in enumerate(mapped_headers):
                        if field is None:
                            continue
                        value = values[index] if index < len(values) else None
                        row_dict[field] = value
                    if any(v is not None and str(v).strip() != "" for v in row_dict.values()):
                        data_rows.append(row_dict)
                sheet_rows[sheet_name] = data_rows
        finally:
            workbook.close()

        total_imported = 0
        total_skipped = 0
        template_code = ""
        for sheet_name, data_rows in sheet_rows.items():
            code = self._template_code_for_sheet(sheet_name)
            if not data_rows:
                continue
            template_code = template_code or code
            imported, skipped = self._upsert_items_from_rows(code, data_rows, overwrite)
            total_imported += imported
            total_skipped += skipped
        return {
            "template_code": template_code,
            "imported_count": total_imported,
            "skipped_count": total_skipped,
        }

    # ---------------- 切分预览 ----------------

    def split_preview(
        self,
        file_id: str,
        split_rule: str = "auto",
        regex: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """切分效果预览：解析文件 → 按标题种类/正则模拟切分 → 返回片段列表。

        不落库、不触发 Milvus/向量化；供规则配置时调整正则/标题种类即时查看效果。
        返回 {"segments": [{title, content_preview, length}], "total", "split_rule"}。
        """
        from app.services.cut_service import _split_markdown_by_headings, _split_markdown_by_regex
        from app.services.parse_service import ParseService

        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        split_rule = str(split_rule or "auto").strip() or "auto"
        regex = str(regex or "").strip() or None
        limit = min(max(int(limit or 50), 1), 200)

        parsed = ParseService().parse_document(file_id)
        markdown = parsed.get("markdown") or ""
        if not markdown.strip():
            raise InvalidParamsError("文档解析结果为空，无法预览切分")

        if regex:
            segments = _split_markdown_by_regex(markdown, regex)
        else:
            segments = _split_markdown_by_headings(markdown, split_rule)

        result = []
        for seg in segments[:limit]:
            content = seg.get("content") or ""
            result.append({
                "title": seg.get("title") or "",
                "content_preview": content[:100],
                "length": len(content),
            })
        return {
            "segments": result,
            "total": len(segments),
            "split_rule": split_rule,
            "has_more": len(segments) > limit,
        }

    # ---------------- 内部辅助 ----------------

    def _get_template(self, db: Any, code: str) -> ExtractRuleTemplate:
        """按 template_code 查询未逻辑删除的模板，不存在抛 NotFoundError。"""
        template = db.scalar(
            select(ExtractRuleTemplate).where(
                ExtractRuleTemplate.template_code == code,
                ExtractRuleTemplate.is_deleted == 0,
            ),
        )
        if template is None:
            raise NotFoundError(f"规则模板不存在: {code}")
        return template

    def _get_item(self, db: Any, item_id: int) -> ExtractRuleItem:
        """按 id 查询未逻辑删除的规则项，不存在抛 NotFoundError。"""
        item = db.get(ExtractRuleItem, item_id)
        if item is None or item.is_deleted == 1:
            raise NotFoundError(f"规则项不存在: {item_id}")
        return item

    def _list_items(
        self,
        db: Any,
        code: str,
        include_disabled: bool = False,
    ) -> list[dict[str, Any]]:
        """查询模板下未逻辑删除的规则项，按 sort_order 升序、id 升序。

        include_disabled=False 时仅返回 status=1（供 load_rule_set 使用）。
        """
        stmt = select(ExtractRuleItem).where(
            ExtractRuleItem.template_code == code,
            ExtractRuleItem.is_deleted == 0,
        )
        if not include_disabled:
            stmt = stmt.where(ExtractRuleItem.status == 1)
        stmt = stmt.order_by(ExtractRuleItem.sort_order.asc(), ExtractRuleItem.id.asc())
        rows = db.scalars(stmt).all()
        return [self._item_to_dict(item) for item in rows]

    def _template_to_dict(self, template: ExtractRuleTemplate) -> dict[str, Any]:
        """模板 ORM -> dict（RuleTemplateResp 字段）。"""
        return {
            "template_code": template.template_code,
            "template_name": template.template_name,
            "rule_category": template.rule_category,
            "description": template.description,
            "status": template.status,
            "version": template.version,
            "create_at": template.create_at,
            "update_at": template.update_at,
        }

    def _item_to_dict(self, item: ExtractRuleItem) -> dict[str, Any]:
        """规则项 ORM -> dict（RuleItemResp 字段）。"""
        return {
            "id": item.id,
            "template_code": item.template_code,
            "link_code": item.link_code,
            "link_name": item.link_name,
            "entity_type": item.entity_type,
            "entity_type_code": item.entity_type_code,
            "attr_name": item.attr_name,
            "rule_text": item.rule_text,
            "new_rule_text": item.new_rule_text,
            "supplement_rule": item.supplement_rule,
            "process_mode": item.process_mode,
            "rule_type": item.rule_type,
            "sample_text": item.sample_text,
            "sort_order": item.sort_order,
            "status": item.status,
            "create_at": item.create_at,
            "update_at": item.update_at,
        }

    def _validate_rule_type_value(self, value: Any) -> str | None:
        """校验规则类型（regex/prompt/image），非法抛 InvalidParamsError。"""
        if value is None:
            return None
        v = str(value).strip()
        if v and v not in ("regex", "prompt", "image"):
            raise InvalidParamsError(f"rule_type 只能为 regex/prompt/image，当前: {v}")
        return v or None

    def _resolve_entity_type(
        self,
        db: Any,
        entity_type_code: str,
        fallback: str,
    ) -> str:
        """按 schema 实体编码解析实体中文名；实体不存在抛 InvalidParamsError。

        返回实体 type_name（中文名）；无法解析时返回 fallback。
        """
        entity = db.scalar(
            select(GraphEntityType).where(
                GraphEntityType.type_code == entity_type_code,
                GraphEntityType.is_deleted == 0,
            ),
        )
        if entity is None:
            raise InvalidParamsError(f"schema 实体类型不存在: {entity_type_code}")
        return entity.type_name

    def _validate_link(self, db: Any, link_code: str) -> None:
        """校验链路存在且启用，不存在抛 InvalidParamsError。"""
        link = db.scalar(
            select(GraphSchemaLink).where(
                GraphSchemaLink.link_code == link_code,
                GraphSchemaLink.is_deleted == 0,
            ),
        )
        if link is None:
            raise InvalidParamsError(f"schema 链路不存在: {link_code}")
        if link.status != 1:
            raise InvalidParamsError(f"schema 链路未启用: {link_code}")

    def _template_code_for_sheet(self, sheet_name: str) -> str:
        """sheet 名 -> 模板编码（供导入使用）。"""
        return {
            "案例规则": "case_rule_template",
            "安监报规则": "safety_supervision_rule_template",
        }.get(sheet_name, "imported_rule_template")

    def _upsert_items_from_rows(
        self,
        code: str,
        rows: list[dict[str, Any]],
        overwrite: bool,
    ) -> tuple[int, int]:
        """将解析出的行写入模板（不存在时先创建模板），返回 (imported, skipped)。

        匹配键：entity_type + attr_name + rule_text（attr_name/rule_text 为 None 时按空串参与匹配）。
        """
        imported = 0
        skipped = 0
        with SessionLocal() as db:
            template = db.scalar(
                select(ExtractRuleTemplate).where(
                    ExtractRuleTemplate.template_code == code,
                ),
            )
            if template is None:
                template = ExtractRuleTemplate(
                    template_code=code,
                    template_name=code,
                    description="由 xlsx 规则文件导入生成",
                    status=1,
                    version=1,
                )
                db.add(template)
                db.flush()
            elif template.is_deleted == 1:
                # 物理行被逻辑删除：导入即恢复模板
                template.is_deleted = 0
                template.status = 1
                template.version = (template.version or 1) + 1
            existing = db.scalars(
                select(ExtractRuleItem).where(
                    ExtractRuleItem.template_code == code,
                    ExtractRuleItem.is_deleted == 0,
                ),
            ).all()
            existing_by_key: dict[str, ExtractRuleItem] = {}
            for item in existing:
                key = self._item_match_key(item)
                existing_by_key[key] = item
            for row in rows:
                entity_type = str(row.get("entity_type") or "").strip()
                if not entity_type:
                    skipped += 1
                    continue
                attr_name = self._clean_optional(row.get("attr_name"))
                rule_text = self._clean_optional(row.get("rule_text"))
                match_key = f"{entity_type}\x1f{attr_name}\x1f{rule_text}"
                existing_item = existing_by_key.get(match_key)
                if existing_item is not None:
                    if not overwrite:
                        skipped += 1
                        continue
                    existing_item.new_rule_text = self._clean_optional(row.get("new_rule_text"))
                    existing_item.supplement_rule = self._clean_optional(row.get("supplement_rule"))
                    existing_item.process_mode = self._clean_optional(row.get("process_mode"))
                    existing_item.rule_type = self._validate_rule_type_value(row.get("rule_type"))
                    existing_item.sample_text = self._clean_optional(row.get("sample_text"))
                    if "sort_order" in row and row.get("sort_order") is not None:
                        try:
                            existing_item.sort_order = int(row["sort_order"])
                        except (TypeError, ValueError):
                            pass
                    imported += 1
                    continue
                new_item = ExtractRuleItem(
                    template_code=code,
                    entity_type=entity_type,
                    attr_name=attr_name,
                    rule_text=rule_text,
                    new_rule_text=self._clean_optional(row.get("new_rule_text")),
                    supplement_rule=self._clean_optional(row.get("supplement_rule")),
                    process_mode=self._clean_optional(row.get("process_mode")),
                    rule_type=self._validate_rule_type_value(row.get("rule_type")),
                    sample_text=self._clean_optional(row.get("sample_text")),
                    sort_order=self._to_int(row.get("sort_order"), 0),
                    status=1,
                )
                db.add(new_item)
                existing_by_key[match_key] = new_item
                imported += 1
            db.commit()
        return imported, skipped

    def _item_match_key(self, item: ExtractRuleItem) -> str:
        """规则项匹配键：entity_type + attr_name + rule_text（空值归一化为空串）。"""
        return f"{item.entity_type}\x1f{self._clean_optional(item.attr_name)}\x1f{self._clean_optional(item.rule_text)}"

    @staticmethod
    def _clean_optional(value: Any) -> str | None:
        """可空文本清洗：None/空串 -> None，其余去除首尾空白。"""
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @staticmethod
    def _to_int(value: Any, default: int) -> int:
        """安全转 int，失败返回 default。"""
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
