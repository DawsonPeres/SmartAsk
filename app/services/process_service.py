"""文件处理任务服务：切分/抽取双线中间模块。

- start_cut：发起切分任务（选切分规则 h1/h2/auto），执行解析+切分暂存，待切分审核
- start_extract：发起抽取任务（选链路 + 抽取规则模板），执行解析+切分+抽取落库，待抽取审核
- stop：停止进行中的任务（中止后续阶段流转）
- list / get / progress：任务列表 / 详情 / 进度

任务与 schema 链路（graph_schema_link）及链路概念关联：
抽取线必须绑定链路，concepts 取链路 link_order 概念编码快照。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from app.connectors.mysql import SessionLocal
from app.core.exceptions import InvalidParamsError, NotFoundError, SmartAskError
from app.core.logging import get_logger
from app.models.extract_rule import ExtractRuleTemplate
from app.models.file_info import FileInfo
from app.models.file_process_task import FileProcessTask
from app.models.graph_schema import GraphEntityType, GraphSchemaLink
from app.services.cut_service import CutService
from app.services.extract_service import ExtractService
from app.services.file_service import FileService
from app.services.parse_service import ParseService
from app.utils.ids import generate_id

logger = get_logger("services.process")

_VALID_TASK_TYPES = ("cut", "extract")
_VALID_SPLIT_RULES = ("h1", "h2", "auto")
_VALID_STATUSES = ("pending", "processing", "done", "failed", "stopped")


class ProcessService:
    """文件处理任务服务（无参构造，内部 SessionLocal() 自取会话）。"""

    def __init__(self) -> None:
        self._file_service = FileService()
        self._parse_service = ParseService()
        self._cut_service = CutService()
        self._extract_service = ExtractService()

    # ---------------- 切分线 ----------------

    def start_cut(
        self,
        file_id: str,
        split_rule: str = "auto",
        link_code: str | None = None,
        link_codes: list[str] | None = None,
        split_template: str | None = None,
        plan_id: str | None = None,
        seq: int = 1,
        next_task_id: str | None = None,
    ) -> dict[str, Any]:
        """发起切分任务。

        校验文件存在、切分规则合法；split_template 存在时校验为切分规则模板。
        同文件已有进行中的切分任务时幂等返回。
        流程：创建任务(processing) -> 解析 -> 切分暂存 -> 待切分审核。
        返回任务 dict。
        """
        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        split_rule = str(split_rule or "auto").strip() or "auto"
        if split_rule not in _VALID_SPLIT_RULES:
            raise InvalidParamsError(f"切分规则只能为 {_VALID_SPLIT_RULES}")
        link_code = str(link_code or "").strip() or None
        split_template = str(split_template or "").strip() or None
        # 归一化链路列表（切分线链路为可选辅助）
        codes: list[str] = []
        if link_codes:
            codes = [str(c).strip() for c in link_codes if str(c).strip()]
        if link_code:
            if link_code not in codes:
                codes.append(link_code)
        link_code = codes[0] if codes else None

        self._file_service.get(file_id)
        with SessionLocal() as db:
            if split_template:
                self._validate_cut_template(db, split_template)
            existing = self._find_active(db, file_id, "cut")
            if existing is not None:
                return self._task_to_dict(existing)
            task = FileProcessTask(
                task_id=generate_id("task_"),
                task_type="cut",
                file_id=file_id,
                plan_id=plan_id,
                seq=seq,
                next_task_id=next_task_id,
                link_code=link_code,
                link_codes=codes or None,
                split_rule=split_rule,
                split_template=split_template,
                status="processing",
                stage="parse",
                progress={"parse": 50},
                started_at=datetime.now(),
            )
            db.add(task)
            db.commit()
            task_id = task.task_id

        return self._run_cut(task_id, file_id, split_rule, split_template=split_template)

    def start_extract(
        self,
        file_id: str,
        extract_template: str,
        link_code: str | None = None,
        link_codes: list[str] | None = None,
        plan_id: str | None = None,
        seq: int = 1,
        next_task_id: str | None = None,
    ) -> dict[str, Any]:
        """发起抽取任务。

        校验文件存在、链路（可多选）存在且启用、链路概念存在、抽取模板存在且启用；
        同文件已有进行中的抽取任务时幂等返回。
        流程：创建任务(processing) -> 解析+切分 -> 抽取落库 -> 待抽取审核。
        返回任务 dict。
        """
        file_id = str(file_id or "").strip()
        extract_template = str(extract_template or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        if not extract_template:
            raise InvalidParamsError("抽取任务必须选择抽取规则模板")
        # 归一化链路列表：link_codes 优先，回退单值 link_code
        codes: list[str] = []
        if link_codes:
            codes = [str(c).strip() for c in link_codes if str(c).strip()]
        if link_code and link_code.strip():
            code = link_code.strip()
            if code not in codes:
                codes.append(code)
        if not codes:
            raise InvalidParamsError("抽取任务必须选择至少一条 schema 链路")

        self._file_service.get(file_id)
        with SessionLocal() as db:
            # 校验每条链路 + 合并概念
            links: list[GraphSchemaLink] = []
            concept_set: set[str] = set()
            for code in codes:
                link = self._get_link(db, code)
                links.append(link)
                for c in self._resolve_link_concepts(db, link):
                    concept_set.add(c)
            concepts = sorted(concept_set)
            link_names = "、".join(l.link_name for l in links)
            # 校验抽取模板
            template = db.scalar(
                select(ExtractRuleTemplate).where(
                    ExtractRuleTemplate.template_code == extract_template,
                    ExtractRuleTemplate.is_deleted == 0,
                ),
            )
            if template is None:
                raise InvalidParamsError(f"抽取规则模板不存在: {extract_template}")
            if template.status != 1:
                raise InvalidParamsError(f"抽取规则模板未启用: {extract_template}")
            if template.rule_category != "extract":
                raise InvalidParamsError(f"模板 {extract_template} 不是抽取规则模板（类别: {template.rule_category}）")
            existing = self._find_active(db, file_id, "extract")
            if existing is not None:
                return self._task_to_dict(existing)
            task = FileProcessTask(
                task_id=generate_id("task_"),
                task_type="extract",
                file_id=file_id,
                plan_id=plan_id,
                seq=seq,
                next_task_id=next_task_id,
                link_code=codes[0],
                link_name=link_names,
                link_codes=codes,
                concepts=concepts,
                extract_template=extract_template,
                status="processing",
                stage="parse",
                progress={"parse": 50},
                started_at=datetime.now(),
            )
            db.add(task)
            db.commit()
            task_id = task.task_id

        return self._run_extract(task_id, file_id, extract_template)

    # ---------------- 流水线计划 ----------------

    def start_plan(
        self,
        file_id: str,
        steps: list[str],
        split_rule: str = "auto",
        link_code: str | None = None,
        link_codes: list[str] | None = None,
        extract_template: str | None = None,
        split_template: str | None = None,
    ) -> dict[str, Any]:
        """创建文件级流水线计划：按 steps 顺序依次执行任务。

        steps: 任务类型序列，如 ["cut", "extract"]（先切分后抽取）。
        link_codes: 链路编码列表（可多选，抽取步骤用）。
        split_template: 切分规则模板编码（cut 步骤用，可选）。
        同一 plan_id 下各任务按 seq 串联：当前任务完成后自动创建并执行下一任务。
        返回 {plan_id, tasks: [任务 dict]}。
        """
        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        if not steps:
            raise InvalidParamsError("steps 不能为空")
        for step in steps:
            if step not in _VALID_TASK_TYPES:
                raise InvalidParamsError(f"计划步骤只能为 {_VALID_TASK_TYPES}，当前: {step}")
        # 去重保留顺序
        seen: set[str] = set()
        steps = [s for s in steps if not (s in seen or seen.add(s))]
        # 归一化链路列表
        codes: list[str] = []
        if link_codes:
            codes = [str(c).strip() for c in link_codes if str(c).strip()]
        if link_code and link_code.strip():
            code = link_code.strip()
            if code not in codes:
                codes.append(code)
        if "extract" in steps and not (codes and extract_template):
            raise InvalidParamsError("计划含抽取任务时必须提供 link_codes 与 extract_template")
        if "cut" in steps and not split_rule:
            split_rule = "auto"
        split_template = str(split_template or "").strip() or None

        self._file_service.get(file_id)
        plan_id = generate_id("plan_")
        task_ids: list[str] = []
        with SessionLocal() as db:
            if split_template:
                self._validate_cut_template(db, split_template)
            # 校验所有链路并解析概念（抽取步骤用）
            link_meta: dict[str, tuple[str, list[str]]] = {}
            if "extract" in steps:
                for code in codes:
                    link = self._get_link(db, code)
                    link_meta[code] = (link.link_name, self._resolve_link_concepts(db, link))
            # 先创建全部任务（pending），串联 next_task_id
            for idx, step in enumerate(steps, start=1):
                task_id = generate_id("task_")
                task_ids.append(task_id)
                task = FileProcessTask(
                    task_id=task_id,
                    task_type=step,
                    file_id=file_id,
                    plan_id=plan_id,
                    seq=idx,
                    status="pending",
                    stage=None,
                    progress={},
                )
                if step == "cut":
                    task.split_rule = split_rule
                    task.split_template = split_template
                    task.link_code = codes[0] if codes else None
                    task.link_codes = codes or None
                elif step == "extract":
                    task.link_code = codes[0] if codes else None
                    task.link_codes = codes or None
                    task.link_name = "、".join(v[0] for v in link_meta.values())
                    concept_set: set[str] = set()
                    for _, cpts in link_meta.values():
                        concept_set.update(cpts)
                    task.concepts = sorted(concept_set)
                    task.extract_template = extract_template
                db.add(task)
            db.commit()
            # 回填 next_task_id
            for idx, task_id in enumerate(task_ids):
                next_id = task_ids[idx + 1] if idx + 1 < len(task_ids) else None
                task = db.get(FileProcessTask, task_id)
                task.next_task_id = next_id
            db.commit()

        # 执行第一个任务（后续任务由完成时自动触发）
        first = self.get(task_ids[0])
        try:
            if steps[0] == "cut":
                self._run_cut(task_ids[0], file_id, split_rule, plan_id=plan_id, split_template=split_template)
            else:
                self._run_extract(task_ids[0], file_id, extract_template or "", plan_id=plan_id)
        except SmartAskError as exc:
            # 首任务失败：不阻断，返回失败任务
            logger.warning("流水线首任务失败: plan_id=%s error=%s", plan_id, exc.detail)
        tasks = [self.get(tid) for tid in task_ids]
        return {"plan_id": plan_id, "tasks": tasks}

    # ---------------- 内部执行（供单任务与流水线复用） ----------------

    def _run_cut(
        self,
        task_id: str,
        file_id: str,
        split_rule: str,
        plan_id: str | None = None,
        split_template: str | None = None,
    ) -> dict[str, Any]:
        """执行切分任务主体：解析 -> 切分暂存 -> 完成；完成后推进流水线。"""
        try:
            self._update_progress(task_id, {"parse": 100, "cut": 20})
            self._cut_service.split(
                file_id,
                split_category=split_rule,
                split_template=split_template,
            )
            self._update_stage(task_id, "cut")
            self._finish(task_id, status="done", plan_id=plan_id)
            return self.get(task_id)
        except SmartAskError as exc:
            self._fail(task_id, str(exc.detail))
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("切分任务失败: file_id=%s error=%s", file_id, exc)
            self._fail(task_id, str(exc))
            raise SmartAskError(detail=f"切分任务失败: {exc}") from exc

    def _run_extract(
        self,
        task_id: str,
        file_id: str,
        extract_template: str,
        plan_id: str | None = None,
    ) -> dict[str, Any]:
        """执行抽取任务主体：解析+切分 -> 抽取落库 -> 完成；完成后推进流水线。"""
        try:
            self._update_progress(task_id, {"parse": 100, "extract": 20})
            self._update_stage(task_id, "extract")
            self._extract_service.extract_with_rules(
                file_id,
                template_code=extract_template,
                re_extract=False,
            )
            self._update_progress(task_id, {"parse": 100, "extract": 100})
            self._finish(task_id, status="done", plan_id=plan_id)
            return self.get(task_id)
        except SmartAskError as exc:
            self._fail(task_id, str(exc.detail))
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("抽取任务失败: file_id=%s error=%s", file_id, exc)
            self._fail(task_id, str(exc))
            raise SmartAskError(detail=f"抽取任务失败: {exc}") from exc

    # ---------------- 停止 ----------------

    def stop(self, task_id: str) -> dict[str, Any]:
        """停止任务：状态置 stopped，记录停止时间；不删除已产出数据。"""
        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            if task.status in ("done", "stopped", "failed"):
                return self._task_to_dict(task)
            task.status = "stopped"
            task.stopped_at = datetime.now()
            db.commit()
            db.refresh(task)
        return self._task_to_dict(task)

    # ---------------- 查询 ----------------

    def list(
        self,
        task_type: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """任务分页列表（可按线类型/状态过滤）。返回 {items,total,page,page_size}。"""
        if page < 1 or page_size < 1:
            raise InvalidParamsError("page 与 page_size 必须大于 0")
        if task_type and task_type not in _VALID_TASK_TYPES:
            raise InvalidParamsError(f"task_type 只能为 {_VALID_TASK_TYPES}")
        if status and status not in _VALID_STATUSES:
            raise InvalidParamsError(f"status 只能为 {_VALID_STATUSES}")
        with SessionLocal() as db:
            stmt = select(FileProcessTask).where(FileProcessTask.is_deleted == 0)
            if task_type:
                stmt = stmt.where(FileProcessTask.task_type == task_type)
            if status:
                stmt = stmt.where(FileProcessTask.status == status)
            total = db.scalar(
                select(func.count()).select_from(stmt.subquery()),
            ) or 0
            rows = db.scalars(
                stmt.order_by(FileProcessTask.create_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size),
            ).all()
        items = [self._task_to_dict(t) for t in rows]
        # 附带文件信息（文件名）
        file_ids = {t["file_id"] for t in items}
        if file_ids:
            with SessionLocal() as db:
                files = db.scalars(
                    select(FileInfo).where(FileInfo.file_id.in_(file_ids)),
                ).all()
                file_map = {f.file_id: f for f in files}
            for item in items:
                f = file_map.get(item["file_id"])
                if f:
                    item["file_name"] = f.original_name
                    item["file_status"] = f.status
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def get(self, task_id: str) -> dict[str, Any]:
        """任务详情（含文件信息、链路概念）。不存在抛 NotFoundError。"""
        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            file = db.get(FileInfo, task.file_id)
        result = self._task_to_dict(task)
        if file:
            result["file_name"] = file.original_name
            result["file_status"] = file.status
        return result

    def progress(self, task_id: str) -> dict[str, Any]:
        """任务实时进度。返回 {task_id, task_type, file_id, status, stage, progress}。"""
        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
        return {
            "task_id": task.task_id,
            "task_type": task.task_type,
            "file_id": task.file_id,
            "status": task.status,
            "stage": task.stage,
            "progress": task.progress or {},
        }

    # ---------------- 内部辅助 ----------------

    def _find_active(
        self,
        db: Any,
        file_id: str,
        task_type: str,
    ) -> FileProcessTask | None:
        """查询同文件同线未完成的任务（pending/processing）。"""
        return db.scalar(
            select(FileProcessTask).where(
                FileProcessTask.file_id == file_id,
                FileProcessTask.task_type == task_type,
                FileProcessTask.is_deleted == 0,
                FileProcessTask.status.in_(("pending", "processing")),
            ),
        )

    def _get_task(self, db: Any, task_id: str) -> FileProcessTask:
        """按 task_id 查询未逻辑删除的任务，不存在抛 NotFoundError。"""
        task = db.scalar(
            select(FileProcessTask).where(
                FileProcessTask.task_id == task_id,
                FileProcessTask.is_deleted == 0,
            ),
        )
        if task is None:
            raise NotFoundError(f"处理任务不存在: {task_id}")
        return task

    def _get_link(self, db: Any, link_code: str) -> GraphSchemaLink:
        """按 link_code 查询启用链路，不存在/未启用抛 InvalidParamsError。"""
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
        return link

    def _validate_cut_template(self, db: Any, split_template: str) -> None:
        """校验切分规则模板存在、启用且类别为 cut。"""
        template = db.scalar(
            select(ExtractRuleTemplate).where(
                ExtractRuleTemplate.template_code == split_template,
                ExtractRuleTemplate.is_deleted == 0,
            ),
        )
        if template is None:
            raise InvalidParamsError(f"切分规则模板不存在: {split_template}")
        if template.status != 1:
            raise InvalidParamsError(f"切分规则模板未启用: {split_template}")
        if template.rule_category != "cut":
            raise InvalidParamsError(f"模板 {split_template} 不是切分规则模板（类别: {template.rule_category}）")

    def _resolve_link_concepts(
        self,
        db: Any,
        link: GraphSchemaLink,
    ) -> list[str]:
        """校验链路概念存在并返回概念编码列表。"""
        order = link.link_order or []
        concepts: list[str] = []
        for code in order:
            entity = db.scalar(
                select(GraphEntityType).where(
                    GraphEntityType.type_code == code,
                    GraphEntityType.is_deleted == 0,
                ),
            )
            if entity is None:
                raise InvalidParamsError(f"链路概念不存在或已停用: {code}")
            concepts.append(code)
        return concepts

    def _update_progress(self, task_id: str, progress: dict[str, Any]) -> None:
        """更新任务进度 JSON。"""
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            merged = dict(task.progress or {})
            merged.update(progress)
            task.progress = merged
            db.commit()

    def _update_stage(self, task_id: str, stage: str) -> None:
        """更新任务当前阶段。"""
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            task.stage = stage
            db.commit()

    def _finish(self, task_id: str, status: str = "done", plan_id: str | None = None) -> None:
        """任务完成：status=done、finished_at；若为流水线且存在下一任务则自动启动。"""
        next_task_id: str | None = None
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            task.status = status
            task.finished_at = datetime.now()
            next_task_id = task.next_task_id
            db.commit()

        # 流水线推进：启动 pending 的下一任务
        if status == "done" and next_task_id:
            with SessionLocal() as db:
                next_task = db.get(FileProcessTask, next_task_id)
                if next_task is None or next_task.status != "pending":
                    return
                n_type = next_task.task_type
                n_file = next_task.file_id
                n_split = next_task.split_rule or "auto"
                n_split_tpl = next_task.split_template
                n_template = next_task.extract_template or ""
                next_task.status = "processing"
                next_task.started_at = datetime.now()
                db.commit()
            try:
                if n_type == "cut":
                    self._run_cut(next_task_id, n_file, n_split, plan_id=plan_id, split_template=n_split_tpl)
                else:
                    self._run_extract(next_task_id, n_file, n_template, plan_id=plan_id)
            except SmartAskError as exc:
                logger.warning("流水线下一任务启动失败: task_id=%s error=%s", next_task_id, exc.detail)

    def _fail(self, task_id: str, error: str) -> None:
        """任务失败：status=failed、error_msg、finished_at。"""
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            task.status = "failed"
            task.error_msg = error
            task.finished_at = datetime.now()
            db.commit()

    def _task_to_dict(self, task: FileProcessTask) -> dict[str, Any]:
        """任务 ORM -> dict。"""
        return {
            "task_id": task.task_id,
            "task_type": task.task_type,
            "file_id": task.file_id,
            "plan_id": task.plan_id,
            "seq": task.seq,
            "next_task_id": task.next_task_id,
            "link_code": task.link_code,
            "link_name": task.link_name,
            "link_codes": task.link_codes or [],
            "concepts": task.concepts or [],
            "split_rule": task.split_rule,
            "split_template": task.split_template,
            "extract_template": task.extract_template,
            "status": task.status,
            "stage": task.stage,
            "progress": task.progress or {},
            "error_msg": task.error_msg,
            "started_at": task.started_at,
            "stopped_at": task.stopped_at,
            "finished_at": task.finished_at,
            "create_at": task.create_at,
            "update_at": task.update_at,
        }


process_service: ProcessService = ProcessService()
