"""抽取规则配置路由：/knowledge/extract-rule 系列。

路由薄层：仅做参数转发与 ApiResponse 包装，业务逻辑全部在
RuleService（app.services.rule_service，无参构造）中。

服务契约（返回 dict）：
- list_templates(page=1, page_size=20) -> {items,total,page,page_size}
- create_template(req: RuleTemplateCreateReq) -> 模板 dict
- update_template(code, req: RuleTemplateUpdateReq) -> 模板 dict
- get_template_detail(code) -> {template, items}
- add_item(req: RuleItemCreateReq) -> 规则项 dict
- update_item(item_id, req: RuleItemUpdateReq) -> 规则项 dict
- delete_item(item_id) -> {deleted, item_id}
- delete_template(code) -> {deleted, template_code, deleted_items}
- load_rule_set(template_code) -> {template, items}
- import_from_xlsx(xlsx_path, overwrite=True) -> {template_code, imported_count, skipped_count}
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends

from app.core.response import ApiResponse, PageData
from app.schemas.common import PageReq
from app.schemas.rule import (
    RuleImportResp,
    RuleItemCreateReq,
    RuleItemResp,
    RuleItemUpdateReq,
    RuleTemplateCreateReq,
    RuleTemplateDetailResp,
    RuleTemplateResp,
    RuleTemplateUpdateReq,
)
from app.services.rule_service import RuleService

router = APIRouter(prefix="/knowledge/extract-rule", tags=["抽取规则配置"])


# ---------------------------------------------------------------------------
# 规则模板
# ---------------------------------------------------------------------------
def _service() -> RuleService:
    """规则服务实例（无参构造）。"""
    return RuleService()


@router.get("/templates", response_model=ApiResponse[PageData[RuleTemplateResp]])
def list_rule_templates(
    page_req: Annotated[PageReq, Depends()],
    rule_category: str | None = None,
) -> ApiResponse[PageData[RuleTemplateResp]]:
    """模板列表（分页，仅启用模板；可按规则类别过滤 extract/cut）。"""
    result = _service().list_templates(
        page=page_req.page,
        page_size=page_req.page_size,
        rule_category=rule_category,
    )
    return ApiResponse.ok(
        PageData(
            items=result.get("items", []),
            total=result.get("total", 0),
            page=page_req.page,
            page_size=page_req.page_size,
        )
    )


@router.post("/templates", response_model=ApiResponse[RuleTemplateResp])
def create_rule_template(
    req: RuleTemplateCreateReq,
) -> ApiResponse[RuleTemplateResp]:
    """新建抽取规则模板。"""
    return ApiResponse.ok(_service().create_template(req))


@router.put("/templates/{code}", response_model=ApiResponse[RuleTemplateResp])
def update_rule_template(
    code: str,
    req: RuleTemplateUpdateReq,
) -> ApiResponse[RuleTemplateResp]:
    """修改抽取规则模板。"""
    return ApiResponse.ok(_service().update_template(code, req))


@router.delete("/templates/{code}", response_model=ApiResponse[dict])
def delete_rule_template(
    code: str,
) -> ApiResponse[dict]:
    """删除抽取规则模板（级联逻辑删除规则项）。"""
    return ApiResponse.ok(_service().delete_template(code))


# ---------------------------------------------------------------------------
# 规则明细
# ---------------------------------------------------------------------------
@router.get("/templates/{code}/detail", response_model=ApiResponse[RuleTemplateDetailResp])
def get_rule_template_detail(
    code: str,
) -> ApiResponse[RuleTemplateDetailResp]:
    """模板详情（模板信息 + 规则项列表，按 sort_order 升序）。"""
    detail = _service().get_template_detail(code)
    return ApiResponse.ok(detail)


@router.get("/templates/{code}/items", response_model=ApiResponse[list[RuleItemResp]])
def get_rule_template_items(
    code: str,
) -> ApiResponse[list[RuleItemResp]]:
    """模板规则明细列表（含停用项，按 sort_order 升序）。"""
    detail = _service().get_template_detail(code)
    return ApiResponse.ok(detail.get("items", []))


@router.post("/templates/{code}/items", response_model=ApiResponse[RuleItemResp])
def add_rule_item(
    code: str,
    req: RuleItemCreateReq,
) -> ApiResponse[RuleItemResp]:
    """新增规则明细（所属模板必须启用）。"""
    return ApiResponse.ok(_service().add_item(req))


@router.put("/items/{item_id}", response_model=ApiResponse[RuleItemResp])
def update_rule_item(
    item_id: int,
    req: RuleItemUpdateReq,
) -> ApiResponse[RuleItemResp]:
    """修改规则明细。"""
    return ApiResponse.ok(_service().update_item(item_id, req))


@router.delete("/items/{item_id}", response_model=ApiResponse[dict])
def delete_rule_item(
    item_id: int,
) -> ApiResponse[dict]:
    """删除规则明细（逻辑删除）。"""
    return ApiResponse.ok(_service().delete_item(item_id))


# ---------------------------------------------------------------------------
# xlsx 导入
# ---------------------------------------------------------------------------
@router.post("/import-xlsx", response_model=ApiResponse[RuleImportResp])
def import_rule_xlsx(
    xlsx_path: Annotated[str, Body(embed=True)],
    overwrite: Annotated[bool, Body(embed=True)] = True,
) -> ApiResponse[RuleImportResp]:
    """从 xlsx 导入抽取规则（案例规则/安监报规则两个 sheet）。"""
    result = _service().import_from_xlsx(xlsx_path=xlsx_path, overwrite=overwrite)
    return ApiResponse.ok(
        RuleImportResp(
            template_code=result.get("template_code", ""),
            imported_count=result.get("imported_count", 0),
            skipped_count=result.get("skipped_count", 0),
        )
    )


@router.post("/split-preview", response_model=ApiResponse[dict])
def split_rule_preview(
    file_id: Annotated[str, Body(embed=True)],
    split_rule: Annotated[str, Body(embed=True)] = "auto",
    regex: Annotated[str | None, Body(embed=True)] = None,
    limit: Annotated[int, Body(embed=True)] = 50,
) -> ApiResponse[dict]:
    """切分效果预览：解析文件并按标题种类/正则模拟切分，返回片段列表。"""
    return ApiResponse.ok(
        _service().split_preview(
            file_id=file_id,
            split_rule=split_rule,
            regex=regex,
            limit=limit,
        )
    )
