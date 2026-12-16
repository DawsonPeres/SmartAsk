"""抽取业务服务：LLM 三元组抽取、Schema 过滤、实体标准化与相似融合、落库。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import delete, func, or_, select, update

from app.connectors.langextract import lang_extract_client
from app.connectors.llm import llm_client
from app.connectors.mysql import SessionLocal
from app.core.constants import FileStatus, ReviewStatus
from app.core.exceptions import (
    ErrorCode,
    FileNotFoundError,
    InvalidParamsError,
    NotFoundError,
    SmartAskError,
)
from app.services.prompt_builder import PromptBuilder
from app.core.logging import get_logger
from app.models.extraction import (
    FileExtractionAttribute,
    FileExtractionConcept,
    FileExtractionEntity,
    FileExtractionRelation,
)
from app.models.file_info import FileInfo
from app.services.parse_service import ParseService
from app.utils.ids import generate_id
from app.utils.similarity import levenshtein_ratio
from app.utils.text import normalize_text

logger: logging.Logger = get_logger("services.extract")

# 相似融合阈值（归一化编辑距离相似度 >= 阈值视为同一实体）
_MERGE_SIMILARITY_THRESHOLD: float = 0.88
# 单次抽取的 LLM 输入上限（字符）
_EXTRACT_CHAR_LIMIT: int = 6000
# 关系类型白名单（Schema 约束；空集合表示不限制）
_RELATION_TYPE_WHITELIST: set[str] = set()

# 规则模板编码别名：profile 代码 -> 数据库模板编码
_TEMPLATE_CODE_ALIASES: dict[str, str] = {
    "classic_case": "case_rule_template",
    "anjianbao": "safety_supervision_rule_template",
    "case_rule_template": "case_rule_template",
    "safety_supervision_rule_template": "safety_supervision_rule_template",
}
# 默认规则模板（经典案例）
_DEFAULT_TEMPLATE_CODE: str = "classic_case"


def _extract_json_block(raw: str) -> dict[str, Any] | None:
    """从 LLM 输出中提取 JSON 对象（容忍 ```json 围栏与前后噪声）。"""
    if not raw:
        return None
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        pass
    # 尝试从第一个 { 到最后一个 } 截取
    start = text.find("{")
    end = text.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(text[start : end + 1])
        except (TypeError, ValueError):
            return None
    return None


def _normalize_entity_name(name: str) -> str:
    """实体名标准化：归一化文本 + 压缩空白。"""
    if not name:
        return ""
    normalized = normalize_text(name)
    return re.sub(r"\s+", "", normalized)


def _is_valid_entity(item: Any) -> bool:
    """实体合法性校验：必须有非空名称，且不能全是标点/数字。"""
    if isinstance(item, dict):
        name = str(item.get("name") or item.get("entity_name") or item.get("entity") or "").strip()
    else:
        name = str(item or "").strip()
    if not name:
        return False
    if _normalize_entity_name(name).isdigit() or _normalize_entity_name(name) in {"", "无", "null", "none"}:
        return False
    return True


def _is_valid_relation(item: dict[str, Any]) -> bool:
    """关系合法性校验：三要素齐全且非占位符。"""
    from_name = str(item.get("from") or item.get("source") or item.get("head") or "").strip()
    to_name = str(item.get("to") or item.get("target") or item.get("tail") or "").strip()
    rel = str(item.get("relation") or item.get("type") or item.get("name") or "").strip()
    if not (from_name and to_name and rel):
        return False
    for name in (from_name, to_name, rel):
        norm = _normalize_entity_name(name)
        if not norm or norm in {"无", "null", "none", "未知"}:
            return False
    if _RELATION_TYPE_WHITELIST and rel not in _RELATION_TYPE_WHITELIST:
        return False
    return True


class ExtractService:
    """抽取域业务服务。"""

    def __init__(self) -> None:
        self._parse_service = ParseService()

    def extract(
        self,
        file_id: str,
        re_extract: bool = False,
    ) -> dict[str, Any]:
        """抽取文件实体/关系/概念并落库（规则驱动入口，保留原签名兼容）。

        流程：解析文档 -> 规则模板识别 -> PromptBuilder 构建三要素 ->
        LangExtractClient 抽取 -> 实体标准化 + 相似融合 -> 关系重定向
        -> 落库。规则模板不存在时回退到裸 LLM 路径（deprecated）。
        re_extract=True 时先清空该文件既有抽取结果。
        """
        record = self._get_file(file_id)
        template_code = self.detect_template(file_id, record.original_name)
        return self.extract_with_rules(file_id, template_code=template_code, re_extract=re_extract)

    def extract_with_rules(
        self,
        file_id: str,
        template_code: str = _DEFAULT_TEMPLATE_CODE,
        re_extract: bool = False,
        disambiguation: str | None = None,
    ) -> dict[str, Any]:
        """按规则模板抽取文件实体/关系/概念并落库（langextract 引擎）。

        流程：解析文档 -> clean_text -> PromptBuilder.build_all(template_code)
        -> LangExtractClient.extract -> 实体标准化 + 相似融合（复用现有
        _merge_entities / _normalize_entity_name）-> 关系重定向 -> 落库
        （复用现有落库逻辑，抽取结果对齐现有结构）。

        Args:
            file_id: 文件 ID。
            template_code: 规则模板编码（profile 名或数据库模板编码，
                经 _resolve_template_code 归一；缺省 classic_case）。
            re_extract: True 时先清空该文件既有抽取结果。

        Returns:
            {"entities": n, "relations": n, "concepts": n}（落库计数）。

        Raises:
            SmartAskError: 解析内容为空 / 规则模板缺失且回退失败 / 抽取失败。
        """
        logger.info("[抽取] 文件 %s 开始抽取（模板 %s）", file_id, template_code)
        self._get_file(file_id)
        if re_extract:
            self._clear_extraction(file_id)

        parsed = self._parse_service.parse_document(file_id)
        markdown = parsed.get("markdown") or ""
        cleaned = self._parse_service.clean_text(markdown)
        if not cleaned.strip():
            raise SmartAskError(ErrorCode.EXTRACTION_FAILED, "解析内容为空，无法抽取")

        # 规则模板缺失或 langextract 不可用时回退到裸 LLM 路径（不阻塞抽取）；
        # 真实抽取失败（模型错误）仍由 lang_extract_client 抛 SmartAskError。
        try:
            resolved = self._resolve_template_code(template_code)
            built = PromptBuilder().build_all(resolved)
            raw_triples = lang_extract_client.extract(
                text=cleaned,
                prompt_description=built["prompt_description"],
                examples=built["examples"] or None,
                output_schema=built["output_schema"],
                max_char_buffer=2000,
                extraction_passes=1,
                max_workers=1,
            )
        except (NotFoundError, ValueError) as exc:
            logger.warning(
                "规则模板不可用，回退裸 LLM 抽取: template=%s error=%s",
                template_code, exc,
            )
            raw_triples = self._extract_bare_llm(cleaned)
        except SmartAskError as exc:
            if "langextract" in str(exc.detail).lower():
                logger.warning(
                    "langextract 不可用，回退裸 LLM 抽取: %s",
                    exc.detail,
                )
                raw_triples = self._extract_bare_llm(cleaned)
            else:
                raise

        entities = [e for e in raw_triples.get("entities", []) if _is_valid_entity(e)]
        relations = [r for r in raw_triples.get("relations", []) if _is_valid_relation(r)]
        concepts = raw_triples.get("concepts", []) or []

        # 实体标准化 + 相似融合
        merged = self._merge_entities(entities)
        # 关系重定向到融合后的实体
        relations = self._redirect_relations(relations, merged)

        counts = self._persist_extraction(file_id, merged, relations, concepts, disambiguation=disambiguation)
        logger.info("[抽取] 文件 %s 抽取完成：实体 %d、关系 %d、概念 %d", file_id, counts.get("entities", 0), counts.get("relations", 0), counts.get("concepts", 0))
        self._update_file_status(file_id, FileStatus.EXTRACTING, "抽取完成")
        return counts

    def detect_template(self, file_id: str, filename: str | None = None) -> str:
        """判定文件适用的抽取规则模板（profile）。

        规则：文件名含「安监」-> anjianbao（safety_supervision_rule_template）；
        否则 classic_case（case_rule_template）。可后续配置化。

        Args:
            file_id: 文件 ID（暂未使用，保留作未来配置化入口）。
            filename: 原始文件名；为空时从文件记录读取。

        Returns:
            profile 名（classic_case / anjianbao）。
        """
        name = str(filename or "").strip()
        if not name:
            record = self._get_file(file_id)
            name = str(record.original_name or "").strip()
        if "安监" in name:
            return "anjianbao"
        return "classic_case"

    # ---- 内部辅助 ----

    def _resolve_template_code(self, template_code: str) -> str:
        """把 profile 名 / 数据库模板编码归一为数据库模板编码。

        支持别名：classic_case / anjianbao / case_rule_template /
        safety_supervision_rule_template；未知名保持原样交给 RuleService。
        """
        code = str(template_code or "").strip()
        return _TEMPLATE_CODE_ALIASES.get(code, code)

    def _extract_bare_llm(self, cleaned: str) -> dict[str, Any]:
        """裸 LLM 抽取（回退路径，deprecated）。

        与旧版 extract() 行为一致：调用 LLMClient 输出严格 JSON 三元组。
        """
        return self._call_llm_extract(cleaned)

    def _persist_extraction(
        self,
        file_id: str,
        merged: list[dict[str, Any]],
        relations: list[dict[str, Any]],
        concepts: list[Any],
        disambiguation: str | None = None,
    ) -> dict[str, Any]:
        """把抽取结果落库（概念/实体/属性/关系），返回计数 dict。

        复用原 extract() 的落库逻辑：concept 按 name 复用、实体含同义词、
        属性支持 dict/list 两种形态、关系端点需命中实体。
        """
        # 加载 schema 实体类型（概念），用于抽取实体归类
        from app.models.graph_schema import GraphEntityType
        schema_concepts: list[dict[str, str]] = []
        with SessionLocal() as db2:
            rows = db2.execute(select(GraphEntityType).where(GraphEntityType.is_deleted == 0)).scalars().all()
            schema_concepts = [{"type_code": r.type_code, "type_name": r.type_name} for r in rows]

        with SessionLocal() as db:
            concept_id_by_name: dict[str, str] = {}
            for concept in concepts:
                if isinstance(concept, dict):
                    name = str(concept.get("name") or "").strip()
                    desc = concept.get("description")
                else:
                    name = str(concept or "").strip()
                    desc = None
                if not name:
                    continue
                existing = db.execute(
                    select(FileExtractionConcept).where(
                        FileExtractionConcept.concept_name == name,
                    ),
                ).scalars().first()
                if existing is not None:
                    concept_id_by_name[name] = existing.concept_id
                    continue
                concept_id = generate_id("concept_")
                db.add(FileExtractionConcept(
                    concept_id=concept_id,
                    concept_name=name,
                    description=str(desc) if desc else None,
                ))
                concept_id_by_name[name] = concept_id

            entity_id_by_name: dict[str, str] = {}
            for ent in merged:
                name = str(ent.get("name") or ent.get("entity_name") or "").strip()
                if not name:
                    continue
                entity_id = generate_id("entity_")
                tag = str(ent.get("tag") or ent.get("type") or "").strip() or None
                description = str(ent.get("description") or ent.get("desc") or "").strip() or None
                fragment = str(ent.get("fragment") or ent.get("evidence") or "").strip() or None
                synonyms = ent.get("synonyms") or []
                if isinstance(synonyms, str):
                    synonyms = [synonyms]
                synonyms = [str(s).strip() for s in synonyms if str(s).strip()][:20]
                concept_name = str(ent.get("concept") or "").strip()
                # 优先匹配 schema 实体类型（概念）：tag/type 或显式 concept 与 type_name 匹配
                if not concept_name:
                    for sc in schema_concepts:
                        if str(sc["type_name"]).strip() == (tag or "").strip():
                            concept_name = sc["type_name"]
                            break
                # 在抽取概念中找，找不到则尝试 schema 概念（全局）
                concept_id = concept_id_by_name.get(concept_name)
                if concept_id is None and concept_name:
                    # 匹配 schema 概念：在全局 FileExtractionConcept 中复用或新建
                    sc_match = next(
                        (sc for sc in schema_concepts if str(sc["type_name"]).strip() == concept_name.strip()),
                        None,
                    )
                    if sc_match is not None:
                        existing_concept = db.execute(
                            select(FileExtractionConcept).where(
                                FileExtractionConcept.concept_name == concept_name,
                            ),
                        ).scalars().first()
                        if existing_concept is not None:
                            concept_id = existing_concept.concept_id
                            concept_id_by_name[concept_name] = concept_id
                        else:
                            cid = generate_id("concept_")
                            db.add(FileExtractionConcept(
                                concept_id=cid,
                                concept_name=concept_name,
                                description=f"schema 实体类型 {sc_match['type_code']}",
                            ))
                            concept_id_by_name[concept_name] = cid
                            concept_id = cid
                db.add(FileExtractionEntity(
                    entity_id=entity_id,
                    file_id=file_id,
                    concept_id=concept_id,
                    entity_name=name,
                    tag=tag,
                    disambiguation=str(disambiguation or "").strip() or None,
                    synonyms=synonyms,
                    description=description,
                    fragment=fragment,
                    review_status=ReviewStatus.PENDING.value,
                ))
                entity_id_by_name[name] = entity_id
                attrs = ent.get("attributes") or []
                if isinstance(attrs, dict):
                    attrs = [{"name": k, "value": v} for k, v in attrs.items()]
                for attr in attrs:
                    if not isinstance(attr, dict):
                        continue
                    attr_name = str(attr.get("name") or "").strip()
                    attr_value = str(attr.get("value") or "").strip()
                    if not attr_name or not attr_value:
                        continue
                    db.add(FileExtractionAttribute(
                        entity_id=entity_id,
                        attr_name=attr_name,
                        attr_type=str(attr.get("type") or "").strip() or None,
                        attr_value=attr_value,
                        review_status=ReviewStatus.PENDING.value,
                    ))

            relation_count = 0
            for rel in relations:
                from_name = str(rel.get("from") or rel.get("source") or rel.get("head") or "").strip()
                to_name = str(rel.get("to") or rel.get("target") or rel.get("tail") or "").strip()
                rel_name = str(rel.get("relation") or rel.get("type") or "").strip()
                from_id = entity_id_by_name.get(_normalize_entity_name(from_name)) or entity_id_by_name.get(from_name)
                to_id = entity_id_by_name.get(_normalize_entity_name(to_name)) or entity_id_by_name.get(to_name)
                if not from_id or not to_id:
                    logger.info("关系端点未匹配实体，跳过: %s -> %s", from_name, to_name)
                    continue
                db.add(FileExtractionRelation(
                    relation_id=generate_id("rel_"),
                    file_id=file_id,
                    relation_from=from_id,
                    relation_from_name=from_name,
                    relation_to=to_id,
                    relation_to_name=to_name,
                    relation_type=rel_name,
                    relation_name=rel_name,
                    review_status=ReviewStatus.PENDING.value,
                ))
                relation_count += 1
            db.commit()

        return {
            "entities": len(entity_id_by_name),
            "relations": relation_count,
            "concepts": len(concept_id_by_name),
        }

    def entities(
        self,
        file_id: str,
        concept_id: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """分页查询实体列表，返回 {items, total, page, size}。"""
        page = max(1, int(page or 1))
        size = max(1, min(100, int(size or 20)))
        with SessionLocal() as db:
            conditions = [FileExtractionEntity.file_id == file_id]
            if concept_id:
                conditions.append(FileExtractionEntity.concept_id == concept_id)
            total = db.execute(
                select(func.count()).select_from(FileExtractionEntity).where(*conditions),
            ).scalar() or 0
            stmt = (
                select(FileExtractionEntity)
                .where(*conditions)
                .order_by(FileExtractionEntity.create_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
            items = list(db.execute(stmt).scalars().all())
        return {
            "items": [
                {
                    "entity_id": r.entity_id,
                    "entity_name": r.entity_name,
                    "tag": r.tag,
                    "disambiguation": r.disambiguation,
                    "conflict_status": r.conflict_status,
                    "conflict_with": r.conflict_with,
                    "synonyms": r.synonyms or [],
                    "desc": r.description,
                    "fragment": r.fragment,
                    "review_status": r.review_status,
                }
                for r in items
            ],
            "total": total, "page": page, "size": size,
        }

    def relations(
        self,
        file_id: str,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """分页查询关系列表，返回 {items, total, page, size}。"""
        page = max(1, int(page or 1))
        size = max(1, min(100, int(size or 20)))
        with SessionLocal() as db:
            conditions = [FileExtractionRelation.file_id == file_id]
            total = db.execute(
                select(func.count()).select_from(FileExtractionRelation).where(*conditions),
            ).scalar() or 0
            stmt = (
                select(FileExtractionRelation)
                .where(*conditions)
                .order_by(FileExtractionRelation.create_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
            items = list(db.execute(stmt).scalars().all())
        return {
            "items": [
                {
                    "relation_id": r.relation_id,
                    "relation_from": r.relation_from,
                    "relation_from_name": r.relation_from_name,
                    "relation_to": r.relation_to,
                    "relation_to_name": r.relation_to_name,
                    "relation_type": r.relation_type,
                    "relation_name": r.relation_name,
                    "review_status": r.review_status,
                }
                for r in items
            ],
            "total": total, "page": page, "size": size,
        }

    def concepts(self, file_id: str) -> list[dict[str, Any]]:
        """查询文件涉及的概念列表：[{concept_id, concept_name}]。"""
        with SessionLocal() as db:
            concept_ids = db.execute(
                select(FileExtractionEntity.concept_id)
                .where(
                    FileExtractionEntity.file_id == file_id,
                    FileExtractionEntity.concept_id.is_not(None),
                )
                .distinct(),
            ).scalars().all()
            if not concept_ids:
                return []
            rows = db.execute(
                select(FileExtractionConcept).where(
                    FileExtractionConcept.concept_id.in_(concept_ids),
                ).order_by(FileExtractionConcept.concept_name.asc()),
            ).scalars().all()
        return [
            {"concept_id": c.concept_id, "concept_name": c.concept_name}
            for c in rows
        ]

    def summary(self, file_id: str) -> dict[str, Any]:
        """文件抽取摘要：{basic, entity, abstract}。

        basic=文件基础信息；entity=实体/关系计数；abstract=全文摘要
        （full_summary 为空时调用 LLM 生成并回写）。
        """
        record = self._get_file(file_id)
        with SessionLocal() as db:
            entity_count = db.execute(
                select(func.count()).select_from(FileExtractionEntity).where(FileExtractionEntity.file_id == file_id),
            ).scalar() or 0
            relation_count = db.execute(
                select(func.count()).select_from(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id),
            ).scalar() or 0
        abstract = record.full_summary
        if not abstract:
            parsed = self._parse_service.parse_document(file_id)
            abstract = self._summarize_document(parsed.get("markdown") or "")
            if abstract:
                self._update_file_summary(file_id, abstract)
        return {
            "basic": {
                "file_id": record.file_id,
                "file_name": record.original_name,
                "file_type": record.file_type,
                "status": record.status,
            },
            "entity": {
                "entities": entity_count,
                "relations": relation_count,
            },
            "abstract": abstract,
        }

    def entity_detail(self, entity_id: str) -> dict[str, Any]:
        """实体详情（含属性列表 + 关系列表）。"""
        with SessionLocal() as db:
            entity = db.get(FileExtractionEntity, entity_id)
            if entity is None:
                raise SmartAskError(ErrorCode.EXTRACTION_NOT_FOUND, f"实体不存在: {entity_id}")
            attrs = db.execute(
                select(FileExtractionAttribute).where(
                    FileExtractionAttribute.entity_id == entity_id,
                ),
            ).scalars().all()
            concept_name = None
            if entity.concept_id:
                concept = db.get(FileExtractionConcept, entity.concept_id)
                concept_name = concept.concept_name if concept else None
            # 该实体参与的关系（作为源或目标）
            rel_rows = db.execute(
                select(FileExtractionRelation).where(
                    or_(
                        FileExtractionRelation.relation_from == entity_id,
                        FileExtractionRelation.relation_to == entity_id,
                    ),
                    FileExtractionRelation.file_id == entity.file_id,
                ),
            ).scalars().all()
            relations = [
                {
                    "relation_id": r.relation_id,
                    "relation_from": r.relation_from,
                    "relation_from_name": r.relation_from_name,
                    "relation_to": r.relation_to,
                    "relation_to_name": r.relation_to_name,
                    "relation_type": r.relation_type,
                    "relation_name": r.relation_name,
                }
                for r in rel_rows
            ]
        return {
            "entity_id": entity.entity_id,
            "name": entity.entity_name,
            "tag": entity.tag,
            "concept_id": entity.concept_id,
            "concept_name": concept_name,
            "desc": entity.description,
            "synonyms": entity.synonyms or [],
            "fragment": entity.fragment,
            "img_url": entity.img_url,
            "video_url": entity.video_url,
            "review_status": entity.review_status,
            "disambiguation": entity.disambiguation,
            "conflict_status": entity.conflict_status,
            "conflict_with": entity.conflict_with,
            "attributes": [
                {
                    "name": a.attr_name,
                    "value": a.attr_value,
                    "type": a.attr_type,
                }
                for a in attrs
            ],
            "relations": relations,
        }

    def update_entity(
        self,
        entity_id: str,
        entity_name: str | None = None,
        tag: str | None = None,
        img_url: str | None = None,
        video_url: str | None = None,
        desc: str | None = None,
        synonyms: list[str] | None = None,
        fragment: str | None = None,
    ) -> dict[str, Any]:
        """更新实体字段，返回更新后的实体详情。

        实体改名时同步更新关系表中 relation_from_name / relation_to_name，
        保证审核界面关系列表与实体名一致。
        """
        with SessionLocal() as db:
            entity = db.get(FileExtractionEntity, entity_id)
            if entity is None:
                raise SmartAskError(ErrorCode.EXTRACTION_NOT_FOUND, f"实体不存在: {entity_id}")
            renamed = False
            if entity_name is not None:
                if not entity_name.strip():
                    raise InvalidParamsError("实体名称不能为空")
                new_name = entity_name.strip()
                if new_name != entity.entity_name:
                    renamed = True
                    old_name = entity.entity_name
                    entity.entity_name = new_name
                    # 同步更新关系表的 *_name（作为源或目标的旧名 → 新名）
                    db.execute(
                        update(FileExtractionRelation)
                        .where(FileExtractionRelation.relation_from == entity_id)
                        .values(relation_from_name=new_name),
                    )
                    db.execute(
                        update(FileExtractionRelation)
                        .where(FileExtractionRelation.relation_to == entity_id)
                        .values(relation_to_name=new_name),
                    )
            if tag is not None:
                entity.tag = tag.strip() or None
            if img_url is not None:
                entity.img_url = img_url.strip() or None
            if video_url is not None:
                entity.video_url = video_url.strip() or None
            if desc is not None:
                entity.description = desc.strip() or None
            if fragment is not None:
                entity.fragment = fragment.strip() or None
            if synonyms is not None:
                entity.synonyms = [s.strip() for s in synonyms if s.strip()][:20]
            db.commit()
            entity_id_out = entity.entity_id
        return self.entity_detail(entity_id_out)

    def update_entity_attributes(
        self,
        entity_id: str,
        attributes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """全量替换实体的属性列表（编辑/新增属性）。

        attributes: [{name, value, type?}]，名/值为空的条目跳过。
        返回更新后的实体详情。
        """
        entity_id = str(entity_id or "").strip()
        if not entity_id:
            raise InvalidParamsError("entity_id 不能为空")
        with SessionLocal() as db:
            entity = db.get(FileExtractionEntity, entity_id)
            if entity is None:
                raise SmartAskError(ErrorCode.EXTRACTION_NOT_FOUND, f"实体不存在: {entity_id}")
            db.execute(
                delete(FileExtractionAttribute).where(FileExtractionAttribute.entity_id == entity_id),
            )
            for attr in (attributes or []):
                if not isinstance(attr, dict):
                    continue
                attr_name = str(attr.get("name") or "").strip()
                attr_value = str(attr.get("value") or "").strip()
                if not attr_name:
                    continue
                db.add(FileExtractionAttribute(
                    entity_id=entity_id,
                    attr_name=attr_name,
                    attr_type=str(attr.get("type") or "").strip() or None,
                    attr_value=attr_value,
                    review_status=ReviewStatus.PENDING.value,
                ))
            db.commit()
        logger.info("[抽取] 更新实体 %s 的属性（共 %d 条）", entity_id, len(attributes or []))
        return self.entity_detail(entity_id)

    def create_entity(
        self,
        file_id: str,
        entity_name: str,
        tag: str | None = None,
        concept: str | None = None,
        fragment: str | None = None,
        desc: str | None = None,
        synonyms: list[str] | None = None,
        attributes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """新增实体（手动维护入口），返回新实体详情。"""
        self._get_file(file_id)
        if not entity_name or not entity_name.strip():
            raise InvalidParamsError("实体名称不能为空")
        entity_id = generate_id("entity_")
        with SessionLocal() as db:
            concept_id = None
            if concept:
                concept_row = db.execute(
                    select(FileExtractionConcept).where(
                        FileExtractionConcept.concept_name == concept.strip(),
                    ),
                ).scalars().first()
                if concept_row is None:
                    concept_id = generate_id("concept_")
                    db.add(FileExtractionConcept(
                        concept_id=concept_id,
                        concept_name=concept.strip(),
                    ))
                else:
                    concept_id = concept_row.concept_id
            db.add(FileExtractionEntity(
                entity_id=entity_id,
                file_id=file_id,
                concept_id=concept_id,
                entity_name=entity_name.strip(),
                tag=tag.strip() if tag else None,
                synonyms=[s.strip() for s in (synonyms or []) if s.strip()][:20],
                description=desc.strip() if desc else None,
                fragment=fragment.strip() if fragment else None,
                review_status=ReviewStatus.PENDING.value,
            ))
            for attr in (attributes or []):
                if not isinstance(attr, dict):
                    continue
                attr_name = str(attr.get("name") or "").strip()
                attr_value = str(attr.get("value") or "").strip()
                if not attr_name or not attr_value:
                    continue
                db.add(FileExtractionAttribute(
                    entity_id=entity_id,
                    attr_name=attr_name,
                    attr_value=attr_value,
                    review_status=ReviewStatus.PENDING.value,
                ))
            db.commit()
        return self.entity_detail(entity_id)

    def delete_entity(self, entity_id: str) -> dict[str, Any]:
        """删除实体及其属性、关联关系（MySQL + 同步删除 Neo4j 节点与关系）。"""
        with SessionLocal() as db:
            entity = db.get(FileExtractionEntity, entity_id)
            if entity is None:
                raise SmartAskError(ErrorCode.EXTRACTION_NOT_FOUND, f"实体不存在: {entity_id}")
            file_id = entity.file_id
            db.execute(
                delete(FileExtractionAttribute).where(FileExtractionAttribute.entity_id == entity_id),
            )
            db.execute(
                delete(FileExtractionRelation).where(
                    (FileExtractionRelation.relation_from == entity_id)
                    | (FileExtractionRelation.relation_to == entity_id),
                ),
            )
            db.delete(entity)
            db.commit()
        # 同步删除 Neo4j 节点（DETACH DELETE 一并删除关联关系），best-effort
        neo4j_deleted = False
        try:
            from app.connectors.neo4j import neo4j_client
            neo4j_client.execute_write(
                "MATCH (n:KgmsEntity {entity_id: $eid}) DETACH DELETE n",
                {"eid": entity_id},
            )
            neo4j_deleted = True
            logger.info("[抽取] 删除实体 %s 并同步删除 Neo4j 节点", entity_id)
        except Exception as exc:  # noqa: BLE001 - Neo4j 删除失败不阻断
            logger.warning("删除 Neo4j 实体节点失败（忽略）: %s", exc)
        return {"deleted": True, "entity_id": entity_id, "file_id": file_id, "neo4j_deleted": neo4j_deleted}

    def conflicts(self, file_id: str) -> list[dict[str, Any]]:
        """抽取冲突：新抽取实体与已有实体名称相似但非完全一致。

        返回 [{exist, new}]：exist=已存在实体名，new=新抽取（候选）实体名。
        """
        self._get_file(file_id)
        parsed = self._parse_service.parse_document(file_id)
        cleaned = self._parse_service.clean_text(parsed.get("markdown") or "")
        if not cleaned.strip():
            return []
        raw_triples = self._call_llm_extract(cleaned)
        candidates = [
            str(e.get("name") or e.get("entity_name") or "").strip()
            for e in raw_triples.get("entities", [])
            if _is_valid_entity(e)
        ]
        with SessionLocal() as db:
            existing_rows = db.execute(
                select(FileExtractionEntity).where(FileExtractionEntity.file_id == file_id),
            ).scalars().all()
        existing_names = {r.entity_name for r in existing_rows}
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for cand in candidates:
            norm = _normalize_entity_name(cand)
            if not norm or norm in seen:
                continue
            seen.add(norm)
            for exist in existing_names:
                if _normalize_entity_name(exist) == norm:
                    break
                if levenshtein_ratio(exist, cand) >= _MERGE_SIMILARITY_THRESHOLD:
                    result.append({"exist": exist, "new": cand})
                    break
        return result

    def judgment_conflict(self, entity_name: str, tag: str | None = None) -> dict[str, Any]:
        """冲突裁决：判断给定实体名是否与库中已有实体构成冲突。

        返回 {conflict, matched, similarity, message}。
        """
        if not entity_name or not entity_name.strip():
            raise InvalidParamsError("实体名称不能为空")
        with SessionLocal() as db:
            conditions = [FileExtractionEntity.entity_name == entity_name]
            if tag:
                conditions.append(FileExtractionEntity.tag == tag)
            rows = db.execute(
                select(FileExtractionEntity).where(*conditions),
            ).scalars().all()
            if rows:
                return {
                    "conflict": True,
                    "matched": rows[0].entity_id,
                    "similarity": 1.0,
                    "message": "同名实体已存在",
                }
            all_rows = db.execute(select(FileExtractionEntity)).scalars().all()
        best: tuple[float, str, str] | None = None
        for row in all_rows:
            sim = levenshtein_ratio(row.entity_name, entity_name)
            if best is None or sim > best[0]:
                best = (sim, row.entity_id, row.entity_name)
        if best is not None and best[0] >= _MERGE_SIMILARITY_THRESHOLD:
            return {
                "conflict": True,
                "matched": best[1],
                "similarity": best[0],
                "message": f"与已有实体相似度 {best[0]:.2f}，可能为同一实体",
            }
        return {"conflict": False, "matched": None, "similarity": 0.0, "message": "无冲突"}

    # ---- 内部辅助 ----

    def _get_file(self, file_id: str) -> FileInfo:
        """按 ID 获取文件记录。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None or record.is_deleted == 1:
                raise FileNotFoundError(f"文件不存在: {file_id}")
            return record

    def _update_file_status(
        self,
        file_id: str,
        status: FileStatus,
        reason: str | None = None,
    ) -> None:
        """更新文件状态。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None:
                return
            record.status = status.value
            if reason is not None:
                record.reason = reason
            db.commit()

    def _update_file_summary(self, file_id: str, abstract: str) -> None:
        """回写文件全文摘要。"""
        with SessionLocal() as db:
            record = db.get(FileInfo, file_id)
            if record is None:
                return
            record.full_summary = abstract
            db.commit()

    def _apply_schema_relations(self, file_id: str, disambiguation: str | None = None) -> int:
        """根据 schema 关系类型（from_type/to_type）自动建立抽取实体间关系。

        逻辑：
        1. 加载 schema 关系类型（graph_relation_type, status=1）
        2. 加载实体类型（graph_entity_type）建立 type_code → type_name 映射
        3. 查该文件抽取实体（按 disambiguation），按概念分组
        4. 对每条 schema 关系：from_type 概念实体 × to_type 概念实体 全量关联
        5. 已存在相同关系（from/relation/to）跳过
        返回新增关系数。
        """
        from app.models.graph_schema import GraphEntityType, GraphRelationType
        from app.models.extraction import FileExtractionConcept

        with SessionLocal() as db:
            rel_types = db.execute(
                select(GraphRelationType).where(
                    GraphRelationType.status == 1,
                    GraphRelationType.is_deleted == 0,
                ),
            ).scalars().all()
            ent_types = db.execute(
                select(GraphEntityType).where(GraphEntityType.is_deleted == 0),
            ).scalars().all()
            # type_code -> type_name
            type_name_by_code: dict[str, str] = {
                r.type_code: r.type_name for r in ent_types
            }
            # 查该文件实体（带概念）
            entities = db.execute(
                select(FileExtractionEntity).where(
                    FileExtractionEntity.file_id == file_id,
                ),
            ).scalars().all()
            # 实体按概念名分组：concept_id -> 实体列表
            concept_by_id: dict[str, str] = {}
            if entities:
                cids = {e.concept_id for e in entities if e.concept_id}
                if cids:
                    concepts = db.execute(
                        select(FileExtractionConcept).where(
                            FileExtractionConcept.concept_id.in_(cids),
                        ),
                    ).scalars().all()
                    concept_by_id = {c.concept_id: c.concept_name for c in concepts}
            # 已存在关系 key（from_name|relation|to_name）
            existing_keys: set[tuple[str, str, str]] = set()
            rel_rows = db.execute(
                select(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id),
            ).scalars().all()
            for r in rel_rows:
                existing_keys.add((str(r.relation_from_name or ""), str(r.relation_name or r.relation_type or ""), str(r.relation_to_name or "")))

            created = 0
            # 实体类型名判定：concept_name（若有）> tag（兜底）
            def _entity_type_name(e: FileExtractionEntity) -> str:
                cname = concept_by_id.get(e.concept_id or "") or ""
                return cname.strip() or str(e.tag or "").strip()

            valid_type_names = set(type_name_by_code.values())
            for rt in rel_types:
                # 关系类型的 from_type/to_type 存的是 type_name（中文），也兼容 type_code
                raw_from = str(rt.from_type or "").strip()
                raw_to = str(rt.to_type or "").strip()
                from_tname = type_name_by_code.get(raw_from) or raw_from
                to_tname = type_name_by_code.get(raw_to) or raw_to
                if from_tname not in valid_type_names or to_tname not in valid_type_names:
                    continue
                rel_name = rt.relation_name or ""
                # from 类型实体集合、to 类型实体集合
                from_ents = [e for e in entities if _entity_type_name(e) == from_tname]
                to_ents = [e for e in entities if _entity_type_name(e) == to_tname]
                if not from_ents or not to_ents:
                    continue
                for fe in from_ents:
                    for te in to_ents:
                        if fe.entity_id == te.entity_id:
                            continue
                        key = (str(fe.entity_name or ""), rel_name, str(te.entity_name or ""))
                        if key in existing_keys:
                            continue
                        db.add(FileExtractionRelation(
                            relation_id=generate_id("rel_"),
                            file_id=file_id,
                            relation_from=fe.entity_id,
                            relation_from_name=fe.entity_name,
                            relation_to=te.entity_id,
                            relation_to_name=te.entity_name,
                            relation_type=rel_name,
                            relation_name=rel_name,
                            review_status=ReviewStatus.PENDING.value,
                        ))
                        existing_keys.add(key)
                        created += 1
            db.commit()
        if created:
            logger.info("[抽取] 按 schema 关系类型自动关联 %d 条关系（文件 %s）", created, file_id)
        return created

    def _clear_extraction(self, file_id: str) -> None:
        """清空文件既有抽取结果。"""
        with SessionLocal() as db:
            entity_ids = db.execute(
                select(FileExtractionEntity.entity_id).where(FileExtractionEntity.file_id == file_id),
            ).scalars().all()
            if entity_ids:
                db.execute(
                    delete(FileExtractionAttribute).where(
                        FileExtractionAttribute.entity_id.in_(entity_ids),
                    ),
                )
            db.execute(
                delete(FileExtractionRelation).where(FileExtractionRelation.file_id == file_id),
            )
            db.execute(
                delete(FileExtractionEntity).where(FileExtractionEntity.file_id == file_id),
            )
            db.commit()

    def _call_llm_extract(self, text: str) -> dict[str, Any]:
        """调用 LLM 抽取三元组。

        输入截断至 _EXTRACT_CHAR_LIMIT；解析失败抛 EXTRACTION_FAILED。
        """
        snippet = text[:_EXTRACT_CHAR_LIMIT]
        prompt = ("请从给定技术文档中抽取知识三元组。只输出 JSON，不要解释。\n"
                  "JSON 结构：{\"entities\": [{\"name\": \"实体名\", \"tag\": \"类型\", "
                  "\"description\": \"描述\", \"attributes\": [{\"name\": \"属性名\", "
                  "\"value\": \"属性值\"}], \"concept\": \"所属概念\", \"synonyms\": [\"同义词\"]}], "
                  "\"relations\": [{\"from\": \"头实体名\", \"relation\": \"关系类型\", "
                  "\"to\": \"尾实体名\"}], \"concepts\": [{\"name\": \"概念名\", "
                  "\"description\": \"概念描述\"}]}\n"
                  "要求：实体名称摘录原文，不编造；关系必须连接已抽取实体；"
                  "概念为实体的上位归类。\n\n文档内容：\n" + snippet)
        try:
            raw = llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": "你是铁路知识图谱抽取助手，只输出严格 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=3000,
            )
            parsed = _extract_json_block(raw)
            if parsed is None:
                raise SmartAskError(
                    ErrorCode.EXTRACTION_FAILED,
                    "LLM 抽取输出无法解析为 JSON",
                )
            if not isinstance(parsed, dict):
                raise SmartAskError(ErrorCode.EXTRACTION_FAILED, "LLM 抽取输出结构非法")
            return parsed
        except SmartAskError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise SmartAskError(ErrorCode.EXTRACTION_FAILED, f"LLM 抽取失败: {exc}") from exc

    def _merge_entities(self, entities: list[Any]) -> list[dict[str, Any]]:
        """实体标准化 + 相似融合。

        标准化：名称归一化（全角转半角/小写/去空白）；
        融合：归一化名相同或相似度>=阈值时，保留首个，其余并入同义词。
        """
        merged: list[dict[str, Any]] = []
        seen: dict[str, int] = {}  # normalized name -> merged index
        for ent in entities:
            if not isinstance(ent, dict):
                ent = {"name": str(ent or "")}
            name = str(ent.get("name") or ent.get("entity_name") or ent.get("entity") or "").strip()
            if not name:
                continue
            norm = _normalize_entity_name(name)
            merged_idx = seen.get(norm)
            if merged_idx is None:
                # 相似度融合
                for idx, m in enumerate(merged):
                    if levenshtein_ratio(str(m.get("name") or ""), name) >= _MERGE_SIMILARITY_THRESHOLD:
                        merged_idx = idx
                        break
            if merged_idx is None:
                seen[norm] = len(merged)
                merged.append({
                    "name": name,
                    "tag": str(ent.get("tag") or ent.get("type") or "").strip() or None,
                    "description": str(ent.get("description") or ent.get("desc") or "").strip() or None,
                    "fragment": str(ent.get("fragment") or ent.get("evidence") or "").strip() or None,
                    "concept": str(ent.get("concept") or "").strip() or None,
                    "synonyms": [str(s).strip() for s in (ent.get("synonyms") or []) if str(s).strip()],
                    "attributes": ent.get("attributes") or [],
                })
            else:
                target = merged[merged_idx]
                synonyms = target.setdefault("synonyms", [])
                if name != str(target.get("name") or ""):
                    synonyms.append(name)
                for extra in (ent.get("synonyms") or []):
                    s = str(extra).strip()
                    if s and s not in synonyms and s != str(target.get("name") or ""):
                        synonyms.append(s)
                # 补充属性
                attrs = ent.get("attributes") or []
                if attrs:
                    existing = target.setdefault("attributes", [])
                    existing.extend(attrs)
        return merged

    def _redirect_relations(
        self,
        relations: list[dict[str, Any]],
        merged: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """把关系端点名称重定向到融合后的实体名称。"""
        if not merged:
            return relations
        alias: dict[str, str] = {}  # 别名 -> 规范名
        for m in merged:
            canonical = str(m.get("name") or "")
            if not canonical:
                continue
            alias[_normalize_entity_name(canonical)] = canonical
            for s in (m.get("synonyms") or []):
                alias[_normalize_entity_name(str(s))] = canonical
        redirected: list[dict[str, Any]] = []
        for rel in relations:
            from_name = str(rel.get("from") or rel.get("source") or rel.get("head") or "").strip()
            to_name = str(rel.get("to") or rel.get("target") or rel.get("tail") or "").strip()
            rel_name = str(rel.get("relation") or rel.get("type") or "").strip()
            new_from = alias.get(_normalize_entity_name(from_name), from_name)
            new_to = alias.get(_normalize_entity_name(to_name), to_name)
            redirected.append({"from": new_from, "relation": rel_name, "to": new_to})
        return redirected

    def _summarize_document(self, markdown: str) -> str | None:
        """调用 LLM 生成文档摘要；失败降级返回 None。"""
        if not markdown.strip():
            return None
        snippet = markdown[:_EXTRACT_CHAR_LIMIT]
        prompt = "请对给定技术文档生成 200 字以内的中文摘要，直接输出摘要文本，不要 JSON。"
        try:
            return llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": "你是铁路技术文档摘要助手。"},
                    {"role": "user", "content": prompt + "\n\n" + snippet},
                ],
                temperature=0.1,
                max_tokens=800,
            ).strip() or None
        except SmartAskError as exc:
            logger.warning("文档摘要生成失败（降级）: %s", exc.detail)
            return None