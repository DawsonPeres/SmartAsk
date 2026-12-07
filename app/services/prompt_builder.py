"""提示词构建器：从抽取规则配置（RuleService.load_rule_set）生成 langextract 三要素。

RuleService 契约（由 impl-rule-model 提供，已确认）：
- load_rule_set(template_code) -> {"template": {...}, "items": [规则项 dict]}
- 规则项为「属性级」：一个 (entity_type, attr_name) 一条；attr_name 为空表示
  该实体类型本身的抽取规则（不进属性白名单）。
- 字段：entity_type / attr_name / rule_text / new_rule_text / supplement_rule /
  process_mode / sample_text / sort_order / status。
- 模板编码约定：案例规则 -> case_rule_template；安监报规则 -> safety_supervision_rule_template。
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from typing import Any

from app.core.logging import get_logger
from app.services.rule_service import RuleService

logger: logging.Logger = get_logger("services.prompt_builder")

# 关系抽取项固定类名（与 langextract 约定一致）
_RELATION_CLASS = "关系"

# 提示词中「核心抽取纪律」固定段
_CORE_DISCIPLINE = """【核心抽取纪律】
1. 忠于原文：所有抽取内容必须有原文依据，专业术语、部件名称和型号保留原文写法；原文未提及的属性直接省略，禁止使用「未知」「无」「待定」等占位符。
2. 短语化：现象及原因用简短名词或关键动作短语，禁止输出完整句子；名称与正文分离，证据文本逐字摘录原文。
3. 禁占位：严禁抽取 few-shot 示例中的占位文本；属性值严禁使用「...」「（同上）」等引用或截断。
4. 白名单严格：严格按【允许抽取的实体类型】与【各实体类型允许属性】输出，未列出的实体/属性/关系绝不输出。
5. 完整且不重复：原文明确存在的实体与关系都要抽取；同一实体只输出一次，不换说法重复。
6. 原文摘录型属性：属性值必须逐字摘录原文，禁止改写、概括、截断。"""


class PromptBuilder:
    """按规则模板构建 langextract 提示词 / 输出 Schema / few-shot 示例。

    无参构造，内部持有 :class:`RuleService`。
    """

    def __init__(self) -> None:
        """初始化：创建 RuleService 实例。"""
        self._rule_service = RuleService()

    # ---- 对外入口 ----

    def build_all(self, template_code: str) -> dict[str, Any]:
        """一次构建 prompt_description / output_schema / examples 三要素。

        Args:
            template_code: 规则模板编码（如 case_rule_template）。

        Returns:
            {"prompt_description": str, "output_schema": dict,
             "examples": list[Any]}（examples 为 langextract ExampleData，
             langextract 缺失时为轻量 dict）。

        Raises:
            NotFoundError / SmartAskError: 模板不存在、未启用或规则为空。
        """
        return {
            "prompt_description": self.build_prompt_description(template_code),
            "output_schema": self.build_output_schema(template_code),
            "examples": self.build_examples(template_code),
        }

    def build_prompt_description(self, template_code: str) -> str:
        """从规则集构建抽取提示词。

        提示词结构：角色设定 -> 任务说明 -> 核心抽取纪律 -> 按 entity_type 分组
        的属性抽取规则（rule_text + new_rule_text + supplement_rule + process_mode）。
        """
        rule_set = self._load(template_code)
        items = rule_set.get("items") or []
        if not items:
            logger.warning("规则模板 %s 无启用的规则项，提示词仅含固定段", template_code)

        sections: list[str] = [
            "你是轨道交通领域知识图谱构建专家，精通本体建模与信息抽取。请专业、严谨地执行抽取任务，确保输出符合铁路领域知识图谱质量标准。",
            "请从给定中文轨道交通技术文档中抽取结构化知识图谱，输出严格 JSON。",
            _CORE_DISCIPLINE,
        ]

        # 按 entity_type 分组（保持规则项原有顺序）
        grouped = self._group_by_entity_type(items)
        if grouped:
            sections.append("【各实体类型抽取规则】")
            for entity_type, rules in grouped.items():
                sections.append(f"\n▸ {entity_type}：")
                for rule in rules:
                    parts = self._rule_parts(rule)
                    sections.append("   - " + parts)

        sections.append("【允许抽取的实体类型】")
        entity_types = [e for e in grouped.keys() if e != _RELATION_CLASS]
        sections.append("、".join(entity_types) if entity_types else "（无）")

        sections.append("【关系输出格式】以三元组形式输出，source/target 必须与实体名完全一致；关系用 extraction_class=关系 的记录输出，不作为业务实体。")
        return "\n\n".join(sections)

    def build_output_schema(self, template_code: str) -> dict[str, Any]:
        """从规则集生成 langextract output_schema（JSON Schema）。

        entity_types 列表：每个实体类型一个 item schema；
        该类型下所有 attr_name（非空）作为属性白名单（additionalProperties=False 严格约束）；
        无属性类型放宽（additionalProperties=True 避免误杀）。
        另附加「关系」item schema（from/relation/to）。
        """
        rule_set = self._load(template_code)
        items = rule_set.get("items") or []
        grouped = self._group_by_entity_type(items)

        item_schemas: list[dict[str, Any]] = []
        for entity_type, rules in grouped.items():
            if entity_type == _RELATION_CLASS:
                continue
            attr_names = [
                str(r.get("attr_name") or "").strip()
                for r in rules
                if str(r.get("attr_name") or "").strip()
            ]
            attr_names = list(dict.fromkeys(attr_names))
            item_schemas.append(
                self._entity_item_schema(entity_type, attr_names),
            )

        # 关系 item：from/relation/to 三元组
        item_schemas.append(
            self._entity_item_schema(
                _RELATION_CLASS,
                ["from", "relation", "to"],
            ),
        )

        return {
            "type": "object",
            "properties": {
                "extractions": {
                    "type": "array",
                    "items": {"anyOf": item_schemas} if item_schemas else {},
                },
            },
            "required": ["extractions"],
            "additionalProperties": False,
        }

    def build_examples(self, template_code: str) -> list[Any]:
        """从规则集 sample_text 生成 few-shot 示例。

        每条规则项一个示例：text=sample_text，extractions 含一个抽取项
        （extraction_class=entity_type，extraction_text 为 sample_text 截取；
        attributes 含 attr_name 对应内容）。返回 langextract ExampleData 列表
        （langextract 缺失时回退为轻量 dict，便于离线测试）。
        sample_text 为空跳过该条。
        """
        rule_set = self._load(template_code)
        items = rule_set.get("items") or []
        dict_examples: list[dict[str, Any]] = []
        for rule in items:
            sample_text = str(rule.get("sample_text") or "").strip()
            entity_type = str(rule.get("entity_type") or "").strip()
            if not sample_text or not entity_type:
                continue
            attr_name = str(rule.get("attr_name") or "").strip()
            extraction_text = sample_text[:40] if len(sample_text) > 40 else sample_text
            attrs: dict[str, Any] = {"canonical_text": extraction_text}
            if attr_name:
                attrs[attr_name] = extraction_text
            dict_examples.append({
                "text": sample_text,
                "extractions": [
                    {
                        "extraction_class": entity_type,
                        "extraction_text": extraction_text,
                        "attributes": attrs,
                    },
                ],
            })
        return self._to_langextract_examples(dict_examples)

    # ---- 内部辅助 ----

    def _to_langextract_examples(
        self,
        dict_examples: list[dict[str, Any]],
    ) -> list[Any]:
        """把轻量示例 dict 转换为 langextract ExampleData 列表。

        langextract 缺失时原样返回 dict（便于离线测试与回退）；
        存在时构造 lx.data.ExampleData / lx.data.Extraction 对象，
        满足 langextract 提示词对齐（prompt alignment）的强类型要求。
        """
        if not dict_examples:
            return []
        try:
            import langextract as lx  # type: ignore[import-not-found]
        except Exception:  # noqa: BLE001 - 任意导入错误回退 dict
            logger.warning("langextract 缺失，示例以轻量 dict 返回（仅用于离线测试）")
            return dict_examples

        converted: list[Any] = []
        for example in dict_examples:
            extractions = [
                lx.data.Extraction(
                    extraction_class=str(ext.get("extraction_class") or "").strip(),
                    extraction_text=str(ext.get("extraction_text") or "").strip(),
                    attributes=dict(ext.get("attributes") or {}),
                )
                for ext in (example.get("extractions") or [])
            ]
            converted.append(
                lx.data.ExampleData(
                    text=str(example.get("text") or ""),
                    extractions=extractions,
                )
            )
        return converted

    def _load(self, template_code: str) -> dict[str, Any]:
        """加载规则集并做基础校验。"""
        code = str(template_code or "").strip()
        if not code:
            raise ValueError("template_code 不能为空")
        return self._rule_service.load_rule_set(code)

    def _group_by_entity_type(
        self,
        items: list[dict[str, Any]],
    ) -> "OrderedDict[str, list[dict[str, Any]]]":
        """按 entity_type 分组，保持首次出现顺序。"""
        grouped: "OrderedDict[str, list[dict[str, Any]]]" = OrderedDict()
        for item in items:
            entity_type = str(item.get("entity_type") or "").strip()
            if not entity_type:
                continue
            grouped.setdefault(entity_type, []).append(item)
        return grouped

    def _rule_parts(self, rule: dict[str, Any]) -> str:
        """拼接单条规则项的可读文本（rule_type + rule_text + supplement_rule + process_mode）。

        字段为空时省略；rule_type 作为规则类型前缀标注
        （regex-正则匹配 / prompt-模型提示词 / image-图片，缺省按 prompt 处理）。
        """
        attr_name = str(rule.get("attr_name") or "").strip()
        parts: list[str] = []
        if attr_name:
            parts.append(f"属性[{attr_name}]")
        rule_type = str(rule.get("rule_type") or "").strip() or "prompt"
        rule_type_label = {
            "regex": "正则匹配规则",
            "prompt": "模型提示词规则",
            "image": "图片抽取规则",
        }.get(rule_type, "抽取规则")
        rule_text = str(rule.get("rule_text") or "").strip()
        new_rule_text = str(rule.get("new_rule_text") or "").strip()
        supplement_rule = str(rule.get("supplement_rule") or "").strip()
        process_mode = str(rule.get("process_mode") or "").strip()
        if rule_text:
            parts.append(f"{rule_type_label}：{rule_text}")
        if new_rule_text:
            parts.append(f"新的抽取规则：{new_rule_text}")
        if supplement_rule:
            parts.append(f"补充抽取规则：{supplement_rule}")
        if process_mode:
            parts.append(f"处理方式：{process_mode}")
        return "；".join(parts) or "（无规则文本）"

    def _entity_item_schema(
        self,
        entity_type: str,
        attr_names: list[str],
    ) -> dict[str, Any]:
        """构建单个实体/关系类型的 item schema。

        属性白名单非空时严格约束（additionalProperties=False）；
        无属性时放宽（additionalProperties=True）。
        """
        properties: dict[str, Any] = {entity_type: {"type": "string"}}
        required: list[str] = [entity_type]
        if attr_names:
            properties[entity_type + "_attributes"] = {
                "type": "object",
                "properties": {name: {"type": "string"} for name in attr_names},
                "required": list(attr_names),
                "additionalProperties": False,
            }
            required.append(entity_type + "_attributes")
        return {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": len(attr_names) == 0,
        }


prompt_builder: PromptBuilder = PromptBuilder()
