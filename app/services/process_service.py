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
        split_template: str | None = None,
        task_name: str | None = None,
        plan_id: str | None = None,
        seq: int = 1,
        next_task_id: str | None = None,
    ) -> dict[str, Any]:
        """发起切分任务（异步）。

        校验文件存在、切分规则合法；split_template 存在时校验为切分规则模板。
        切分不需要 schema 链路/实体维度，仅按切分模板（标题种类/正则）切分。
        创建任务后立即返回，后台线程执行流水线（文件前处理->切分->Milvus入库）。
        任务名称默认 文件名+时间戳；同文件已有进行中任务时幂等返回。
        返回任务 dict。
        """
        file_id = str(file_id or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        split_rule = str(split_rule or "auto").strip() or "auto"
        if split_rule not in _VALID_SPLIT_RULES:
            raise InvalidParamsError(f"切分规则只能为 {_VALID_SPLIT_RULES}")
        split_template = str(split_template or "").strip() or None
        task_name = self._resolve_task_name(file_id, task_name)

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
                task_name=task_name,
                file_id=file_id,
                plan_id=plan_id,
                seq=seq,
                next_task_id=next_task_id,
                split_rule=split_rule,
                split_template=split_template,
                status="processing",
                stage="preprocess",
                progress={"preprocess": 10},
                started_at=datetime.now(),
            )
            db.add(task)
            db.commit()
            task_id = task.task_id

        # 异步执行：后台线程运行流水线，立即返回
        self._spawn_async(
            task_id,
            lambda: self._run_cut(task_id, file_id, split_rule, split_template=split_template),
        )
        return self.get(task_id)

    def start_extract(
        self,
        file_id: str,
        extract_template: str,
        task_name: str | None = None,
        disambiguation: str | None = None,
        plan_id: str | None = None,
        seq: int = 1,
        next_task_id: str | None = None,
    ) -> dict[str, Any]:
        """发起抽取任务（异步，与切分任务规则一致）。

        校验文件存在、抽取模板存在且启用；不选链路（去掉链路/概念维度）。
        消歧项（disambiguation）必填，用于实体冲突判断（消歧项+实体名称区分）。
        创建任务后立即返回，后台线程执行流水线（抽取->冲突检测->整理CSV->待审核）。
        任务名称默认 文件名+时间戳；同文件已有进行中任务时幂等返回。
        返回任务 dict。
        """
        file_id = str(file_id or "").strip()
        extract_template = str(extract_template or "").strip()
        disambiguation = str(disambiguation or "").strip()
        if not file_id:
            raise InvalidParamsError("file_id 不能为空")
        if not extract_template:
            raise InvalidParamsError("抽取任务必须选择抽取规则模板")
        if not disambiguation:
            raise InvalidParamsError("抽取任务必须填写消歧项")
        task_name = self._resolve_task_name(file_id, task_name)

        self._file_service.get(file_id)
        with SessionLocal() as db:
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
                task_name=task_name,
                disambiguation=disambiguation,
                file_id=file_id,
                plan_id=plan_id,
                seq=seq,
                next_task_id=next_task_id,
                extract_template=extract_template,
                status="processing",
                stage="preprocess",
                progress={"preprocess": 10},
                started_at=datetime.now(),
            )
            db.add(task)
            db.commit()
            task_id = task.task_id

        # 异步执行：后台线程运行流水线，立即返回
        self._spawn_async(
            task_id,
            lambda: self._run_extract(task_id, file_id, extract_template, disambiguation=disambiguation),
        )
        return self.get(task_id)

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
        disambiguation: str | None = None,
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
        if "extract" in steps:
            disambiguation = str(disambiguation or "").strip()
            if not disambiguation:
                raise InvalidParamsError("计划含抽取任务时必须填写消歧项")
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
                    task.disambiguation = disambiguation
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
                self._run_extract(task_ids[0], file_id, extract_template or "", plan_id=plan_id, disambiguation=disambiguation)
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
        """执行切分任务流水线：文件前处理 -> 切分中 -> 待审核（不入 Milvus）。

        进度阶段：preprocess / cut / cut_done（待审核）。
        切分结果暂存（Redis + 供审核页读取），**审核通过后才写入 Milvus**。
        """
        logger.info("[切分任务 %s] 文件 %s 开始执行", task_id, file_id)
        try:
            # 1) 文件前处理：解析文档
            logger.info("[切分任务 %s] 阶段: 文件前处理", task_id)
            self._log(task_id, file_id, "preprocess", "开始文件前处理（解析文档）")
            self._update_progress(task_id, {"preprocess": 60})
            parsed = self._parse_service.parse_document(file_id)
            markdown = (parsed.get("markdown") or "").strip()
            if not markdown:
                raise SmartAskError(detail="文档解析结果为空")
            logger.info("[切分任务 %s] 文件前处理完成，内容长度 %d", task_id, len(markdown))
            self._log(task_id, file_id, "preprocess", f"文件前处理完成，内容长度 {len(markdown)}")
            self._update_progress(task_id, {"preprocess": 100})

            # 2) 切分中：按模板切分
            logger.info("[切分任务 %s] 阶段: 切分中（策略 %s，模板 %s）", task_id, split_rule, split_template or "手动")
            self._update_stage(task_id, "cut")
            self._log(task_id, file_id, "cut", f"开始切分（策略 {split_rule}，模板 {split_template or '手动'}）")
            slices = self._cut_service.split(
                file_id,
                split_category=split_rule,
                split_template=split_template,
            )
            self._update_progress(task_id, {"cut": 100})
            logger.info("[切分任务 %s] 切分完成，共 %d 个切片，等待审核", task_id, len(slices))
            self._log(task_id, file_id, "cut", f"切分完成，共 {len(slices)} 个切片")

            # 3) 待审核：切分结果已暂存（Redis），等审核通过后入 Milvus
            self._update_stage(task_id, "cut_done")
            logger.info("[切分任务 %s] 阶段: 待审核（切分结果已暂存，审核通过后入 Milvus）", task_id)
            self._log(task_id, file_id, "done", "切分成功，等待审核")
            self._finish(task_id, status="done", plan_id=plan_id)
            return self.get(task_id)
        except SmartAskError as exc:
            self._fail(task_id, str(exc.detail), stage="cut_failed")
            self._log(task_id, file_id, "cut_failed", f"切分失败: {exc.detail}", level="error")
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("切分任务失败: file_id=%s error=%s", file_id, exc)
            self._fail(task_id, str(exc), stage="cut_failed")
            self._log(task_id, file_id, "cut_failed", f"切分失败: {exc}", level="error")
            raise SmartAskError(detail=f"切分任务失败: {exc}") from exc

    def _run_extract(
        self,
        task_id: str,
        file_id: str,
        extract_template: str,
        plan_id: str | None = None,
        disambiguation: str | None = None,
    ) -> dict[str, Any]:
        """执行抽取任务流水线：文件前处理 -> 抽取中 -> 冲突检测 -> 整理中(CSV) -> 待审核。

        进度阶段：preprocess / extract / conflict / organize / extract_done（待审核）。
        文件前处理生成任务摘要；冲突检测对比 Neo4j 已有实体（消歧项+名称）；
        整理中生成 CSV（可下载）；审核通过后才入 Neo4j。
        """
        from app.services.csv_service import CsvService

        logger.info("[抽取任务 %s] 文件 %s 开始执行", task_id, file_id)
        try:
            # 1) 文件前处理：解析 + 生成摘要
            logger.info("[抽取任务 %s] 阶段: 文件前处理", task_id)
            self._log(task_id, file_id, "preprocess", "开始文件前处理（解析文档）")
            self._update_progress(task_id, {"preprocess": 60})
            parsed = self._parse_service.parse_document(file_id)
            markdown = (parsed.get("markdown") or "").strip()
            if not markdown:
                raise SmartAskError(detail="文档解析结果为空")
            # 生成文件摘要（LLM）
            summary = self._summarize_document(markdown)
            self._update_task_summary(task_id, summary)
            self._log(task_id, file_id, "preprocess", f"文件前处理完成，内容长度 {len(markdown)}，已生成摘要")
            self._update_progress(task_id, {"preprocess": 100})

            # 2) 抽取中：按抽取模板抽取概念实体及属性
            logger.info("[抽取任务 %s] 阶段: 抽取中（模板 %s）", task_id, extract_template)
            self._update_stage(task_id, "extract")
            self._log(task_id, file_id, "extract", f"开始抽取（模板 {extract_template}）")
            self._extract_service.extract_with_rules(
                file_id,
                template_code=extract_template,
                re_extract=False,
                disambiguation=disambiguation,
            )
            self._update_progress(task_id, {"extract": 100})
            # 按 schema 关系类型自动关联抽取实体（补全关系）
            schema_rel_count = self._extract_service._apply_schema_relations(file_id, disambiguation)
            self._log(task_id, file_id, "extract", f"抽取完成，按 schema 关系类型自动关联 {schema_rel_count} 条关系")

            # 3) 冲突检测中：抽取实体与 Neo4j 已有实体对比（消歧项+名称）
            logger.info("[抽取任务 %s] 阶段: 冲突检测", task_id)
            self._update_stage(task_id, "conflict")
            self._log(task_id, file_id, "conflict", "开始冲突检测（消歧项+实体名称）")
            from app.services.conflict_service import ConflictService
            conflict_count = ConflictService().detect_conflicts(file_id, disambiguation)
            self._update_progress(task_id, {"conflict": 100})
            self._log(task_id, file_id, "conflict", f"冲突检测完成，发现 {conflict_count} 个冲突实体")

            # 4) 整理中：生成 CSV（实体 + 关系）
            logger.info("[抽取任务 %s] 阶段: 整理中（生成 CSV）", task_id)
            self._update_stage(task_id, "organize")
            self._log(task_id, file_id, "organize", "开始整理生成 CSV")
            csv_service = CsvService()
            entity_bytes, entity_count = csv_service.export_entities(file_id)
            rel_bytes, rel_count = csv_service.export_relations(file_id)
            from app.connectors.storage import storage_client
            storage_client.save_bytes(
                f"export/{task_id}/entities.csv", entity_bytes,
            )
            storage_client.save_bytes(
                f"export/{task_id}/relations.csv", rel_bytes,
            )
            self._update_progress(task_id, {"organize": 100})
            self._log(task_id, file_id, "organize", f"CSV 整理完成：实体 {entity_count} 条，关系 {rel_count} 条")

            # 5) 完成（待审核，不直接入 Neo4j；审核通过后才入库）
            logger.info("[抽取任务 %s] 阶段: 抽取完成，等待审核", task_id)
            self._update_stage(task_id, "extract_done")
            self._log(task_id, file_id, "done", "抽取成功，等待审核")
            self._finish(task_id, status="done", plan_id=plan_id)
            return self.get(task_id)
        except SmartAskError as exc:
            self._fail(task_id, str(exc.detail), stage="extract_failed")
            self._log(task_id, file_id, "extract_failed", f"抽取失败: {exc.detail}", level="error")
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("抽取任务失败: file_id=%s error=%s", file_id, exc)
            self._fail(task_id, str(exc), stage="extract_failed")
            self._log(task_id, file_id, "extract_failed", f"抽取失败: {exc}", level="error")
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

    def delete_task(self, task_id: str) -> dict[str, Any]:
        """删除任务（逻辑删除 is_deleted=1）。"""
        from app.models.file_process_log import FileProcessLog

        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            task.is_deleted = 1
            if task.status in ("pending", "processing"):
                task.status = "stopped"
                task.stopped_at = datetime.now()
            # 级联逻辑删除日志
            logs = db.scalars(
                select(FileProcessLog).where(FileProcessLog.task_id == task_id),
            ).all()
            for log in logs:
                log.is_deleted = 1
            db.commit()
        return {"deleted": True, "task_id": task_id}

    def retry_task(self, task_id: str) -> dict[str, Any]:
        """重新执行失败/停止的任务（复用原配置，异步执行）。

        cut 任务：清空 Redis 暂存后按 split_rule/split_template 重新切分；
        extract 任务：re_extract=True 清旧抽取结果后重新抽取（含冲突检测）。
        """
        from app.models.file_process_log import FileProcessLog
        from app.connectors.redis import get_redis

        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            if task.status not in ("failed", "stopped"):
                raise InvalidParamsError(f"仅失败/停止的任务可重试，当前状态: {task.status}")
            file_id = task.file_id
            task_type = task.task_type
            split_rule = task.split_rule
            split_template = task.split_template
            extract_template = task.extract_template
            disambiguation = task.disambiguation
            # 重置任务状态
            task.status = "processing"
            task.stage = "preprocess"
            task.progress = {"preprocess": 10}
            task.error_msg = None
            task.stopped_at = None
            task.finished_at = None
            task.started_at = datetime.now()
            db.commit()
            # 清空旧日志
            logs = db.scalars(
                select(FileProcessLog).where(FileProcessLog.task_id == task_id),
            ).all()
            for log in logs:
                log.is_deleted = 1
            db.commit()

        # 清理旧暂存/旧抽取结果
        if task_type == "cut":
            redis = get_redis()
            if redis is not None:
                try:
                    from app.services.cut_service import _SPLIT_STAGING_KEY
                    redis.delete(_SPLIT_STAGING_KEY.format(file_id=file_id))
                except Exception:  # noqa: BLE001
                    pass
            self._spawn_async(
                task_id,
                lambda: self._run_cut(task_id, file_id, split_rule or "auto", split_template=split_template),
            )
        else:
            # 抽取重试：清旧抽取结果
            try:
                self._extract_service._clear_extraction(file_id)
            except Exception:  # noqa: BLE001
                logger.warning("清理旧抽取结果失败: file_id=%s", file_id)
            self._spawn_async(
                task_id,
                lambda: self._run_extract(task_id, file_id, extract_template or "", disambiguation=disambiguation),
            )
        logger.info("[重试] 任务 %s 重新执行（%s）", task_id, task_type)
        return self.get(task_id)

    # ---------------- 查询 ----------------

    def list_running(self) -> dict[str, Any]:
        """返回后端进程信息 + 正在后台执行的切分/抽取任务（线程级）。

        进程信息：当前 Python 进程（PID/名称/命令行/内存/启动时间）。
        运行任务：进程内 threading.enumerate() 过滤 process-task-* 线程，
        解析 task_id 查任务详情（状态/阶段/进度）。
        """
        import os
        import threading

        # 进程信息
        pid = os.getpid()
        cmdline = ""
        memory_mb = 0.0
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmdline = f.read().decode("utf-8", errors="replace").replace("\x00", " ").strip()
        except Exception:  # noqa: BLE001
            pass
        try:
            with open(f"/proc/{pid}/status", "r") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        memory_mb = float(line.split()[1]) / 1024.0
                        break
        except Exception:  # noqa: BLE001
            pass
        process_info = {
            "pid": pid,
            "name": "python",
            "cmdline": cmdline[:200],
            "memory_mb": round(memory_mb, 1),
        }

        # 运行任务（进程内线程）
        task_ids: list[str] = []
        for t in threading.enumerate():
            tname = t.name or ""
            if tname.startswith("process-task-") and t.is_alive():
                tid = tname[len("process-task-"):].strip()
                if tid:
                    task_ids.append(tid)
        running_tasks: list[dict[str, Any]] = []
        for tid in task_ids:
            try:
                task = self.get(tid)
                running_tasks.append({
                    "task_id": tid,
                    "task_name": task.get("task_name"),
                    "task_type": task.get("task_type"),
                    "file_id": task.get("file_id"),
                    "status": task.get("status"),
                    "stage": task.get("stage"),
                    "progress": task.get("progress"),
                    "thread_name": f"process-task-{tid}",
                    "started_at": task.get("started_at"),
                })
            except Exception:  # noqa: BLE001 - 任务可能已删除
                continue
        return {"process": process_info, "running_tasks": running_tasks}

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

    def list_logs(self, task_id: str) -> dict[str, Any]:
        """查询任务日志列表（按时间升序）。返回 {"logs": [...]}。"""
        from app.models.file_process_log import FileProcessLog

        task_id = str(task_id or "").strip()
        if not task_id:
            raise InvalidParamsError("task_id 不能为空")
        with SessionLocal() as db:
            self._get_task(db, task_id)
            rows = db.scalars(
                select(FileProcessLog)
                .where(
                    FileProcessLog.task_id == task_id,
                    FileProcessLog.is_deleted == 0,
                )
                .order_by(FileProcessLog.create_at.asc()),
            ).all()
        return {
            "logs": [
                {
                    "log_id": r.log_id,
                    "task_id": r.task_id,
                    "file_id": r.file_id,
                    "stage": r.stage,
                    "level": r.level,
                    "message": r.message,
                    "create_at": r.create_at,
                }
                for r in rows
            ]
        }

    def get_export_file(self, task_id: str, filename: str) -> bytes:
        """读取任务导出 CSV 文件内容（upload/export/{task_id}/{filename}）。"""
        from app.connectors.storage import storage_client

        task_id = str(task_id or "").strip()
        filename = str(filename or "").strip()
        if not task_id or not filename:
            raise InvalidParamsError("task_id 与 filename 不能为空")
        # 限制文件名，防目录穿越
        if "/" in filename or "\\" in filename or filename not in ("entities.csv", "relations.csv"):
            raise InvalidParamsError("非法文件名")
        return storage_client.read_bytes(f"export/{task_id}/{filename}")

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

    def _resolve_task_name(self, file_id: str, task_name: str | None) -> str:
        """解析任务名称：传入则用传入值，否则默认 文件名_YYYYMMDD_HHMM。"""
        name = str(task_name or "").strip()
        if name:
            return name
        # 默认：文件名 + 时间戳
        with SessionLocal() as db:
            file = db.get(FileInfo, file_id)
        base = file.original_name if file and file.original_name else file_id
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        return f"{base}_{ts}"

    def _summarize_document(self, markdown: str, max_len: int = 500) -> str:
        """生成文档摘要（LLM 抽取前 N 字，失败降级为截断）。"""
        try:
            from app.connectors.llm import llm_client
            from app.core.logging import get_logger as _gl
            logger = _gl("services.process")
            prompt = (
                "请用中文总结以下文档的核心内容（200字以内），"
                "概括文档主题、主要实体和关键信息：\n\n" + markdown[:6000]
            )
            resp = llm_client.chat_completion(messages=[{"role": "user", "content": prompt}])
            text = str(resp or "").strip()
            if text:
                return text[:max_len]
        except Exception as exc:  # noqa: BLE001 - 摘要失败降级
            logger.warning("文档摘要生成失败（降级为截断）: %s", exc)
        # 降级：截取开头
        return markdown[:max_len]

    def _update_task_summary(self, task_id: str, summary: str) -> None:
        """更新任务的文件摘要。"""
        with SessionLocal() as db:
            task = db.get(FileProcessTask, task_id)
            if task is not None:
                task.summary = summary
                db.commit()

    def _spawn_async(self, task_id: str, fn: Any) -> None:
        """在后台线程执行任务流水线（daemon 线程，不阻塞请求返回）。"""
        import threading

        def _run() -> None:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - 流水线内部已处理异常并更新任务状态
                logger.error("任务后台执行异常: task_id=%s error=%s", task_id, exc)

        t = threading.Thread(target=_run, name=f"process-task-{task_id}", daemon=True)
        t.start()

    def _fail(self, task_id: str, error: str, stage: str | None = None) -> None:
        """任务失败：status=failed、error_msg、stage（可选）、finished_at。"""
        with SessionLocal() as db:
            task = self._get_task(db, task_id)
            task.status = "failed"
            task.error_msg = error
            if stage:
                task.stage = stage
            task.finished_at = datetime.now()
            db.commit()

    def _log(
        self,
        task_id: str,
        file_id: str | None,
        stage: str | None,
        message: str,
        level: str = "info",
    ) -> None:
        """写任务日志（file_process_log）。"""
        from app.models.file_process_log import FileProcessLog

        with SessionLocal() as db:
            db.add(FileProcessLog(
                log_id=generate_id("log_"),
                task_id=task_id,
                file_id=file_id,
                stage=stage,
                level=level,
                message=message,
            ))
            db.commit()

    def _task_to_dict(self, task: FileProcessTask) -> dict[str, Any]:
        """任务 ORM -> dict。"""
        return {
            "task_id": task.task_id,
            "task_type": task.task_type,
            "task_name": task.task_name,
            "disambiguation": task.disambiguation,
            "summary": task.summary,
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
