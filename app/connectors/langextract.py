"""LangExtract 抽取连接层：封装 langextract 框架，输出 SmartAsk 兼容的抽取结果。

设计要点：
1. 通过 ``settings``（llm_model / llm_base_url / llm_api_key）构造 ModelConfig，
   provider 固定为 ``OpenAILanguageModel``（OpenAI 兼容接口）。
2. ``langextract`` 为可选依赖，导入失败时抛出带安装指引的清晰错误。
3. 把 langextract 的 AnnotatedDocument.extractions 转换为 SmartAsk 现有
   extract_service 输出结构：
   - entities: [{name, tag, description, attributes, concept, synonyms}]
   - relations: [{from, relation, to}]
   - concepts: [{name, description}]
4. 抽取失败统一抛 SmartAskError(EXTRACTION_FAILED)。
"""
from __future__ import annotations

import logging
from typing import Any

from app.core.config import settings
from app.core.exceptions import ErrorCode, SmartAskError
from app.core.logging import get_logger

logger: logging.Logger = get_logger("connectors.langextract")

# 关系抽取项 extraction_class：中标「关系」，LLM 也可能输出 relation/三元组 等
_RELATION_CLASS = "关系"
_RELATION_CLASSES = {"关系", "relation", "relations", "关系三元组", "三元组", "relationship"}
# 关系三元组的字段名（LLM 误把字段名当 extraction_class/实体类型时，作为噪声丢弃）
_RELATION_FIELD_NAMES = {
    "target", "source", "relation", "extraction_class", "relation_type",
    "from", "to", "head", "tail", "主体", "客体", "关系类型", "实体",
}

def _load_langextract() -> Any:
    """懒加载 langextract 模块，缺失时抛出带安装指引的 SmartAskError。

    Returns:
        langextract 顶层模块对象（提供 extract / data / schema 子模块）。

    Raises:
        SmartAskError: langextract 未安装（EXTRACTION_FAILED）。
    """
    try:
        import langextract as lx  # type: ignore[import-not-found]
        return lx
    except Exception as exc:  # noqa: BLE001 - 任意导入错误均视为环境缺失
        logger.error("langextract 导入失败: %s", exc)
        raise SmartAskError(
            ErrorCode.EXTRACTION_FAILED,
            "langextract 未安装或不可用，请先执行 pip install langextract（conda 环境 kg_rag_neo4j）",
        ) from exc

class LangExtractClient:
    """langextract 框架调用封装：文本 -> 结构化抽取结果。

    无参构造；所有模型参数从 :data:`app.core.config.settings` 读取。
    """

    def __init__(self) -> None:
        """初始化：读取 LLM 配置。langextract 模块在首次 extract 时懒加载。"""
        self._model_id: str = settings.llm_model
        self._base_url: str = settings.llm_base_url
        self._api_key: str = settings.llm_api_key

    # ---- 对外主入口 ----

    def extract(
        self,
        text: str,
        prompt_description: str | None = None,
        examples: Any = None,
        output_schema: dict[str, Any] | None = None,
        max_char_buffer: int = 2000,
        extraction_passes: int = 1,
        max_workers: int = 1,
    ) -> dict[str, Any]:
        """调用 langextract 抽取文本，返回 SmartAsk 兼容结果。

        Args:
            text: 待抽取文本（已清洗）。
            prompt_description: 抽取规则提示词；None 时使用内置兜底提示词。
            examples: few-shot 示例序列（langextract ExampleData 列表）。
            output_schema: langextract JSON Schema（dict）；None 时由框架自动推断。
            max_char_buffer: 单次送模型的字符缓冲上限。
            extraction_passes: 抽取轮数（>1 提高召回）。
            max_workers: 并行 worker 数。

        Returns:
            {"entities": [...], "relations": [...], "concepts": [...]}，
            结构对齐 extract_service 现有输出。

        Raises:
            SmartAskError: langextract 缺失或抽取失败（EXTRACTION_FAILED）。
        """
        lx = _load_langextract()
        from langextract.factory import ModelConfig  # type: ignore[import-not-found]

        # OpenAI 兼容接口：api_key 可为占位值，base_url 尾部的 /chat/completions 去掉
        api_key = self._api_key or "not-required"
        base_url = (self._base_url or "").rstrip("/")
        if base_url.endswith("/chat/completions"):
            base_url = base_url[: -len("/chat/completions")]

        config = ModelConfig(
            model_id=self._model_id,
            provider="OpenAILanguageModel",
            provider_kwargs={
                "api_key": api_key,
                "base_url": base_url or None,
                "temperature": 0.1,
            },
        )
        try:
            logger.info("调用 langextract 抽取: %s", text[:100])
            logger.info("调用 langextract 抽取-prompt_description: %s", prompt_description)
            logger.info("调用 langextract 抽取-examples: %s", examples)
            logger.info("调用 langextract 抽取-output_schema: %s", output_schema)
            result = lx.extract(
                text_or_documents=text,
                prompt_description=prompt_description,
                examples=examples,
                config=config,
                output_schema=output_schema,
                max_char_buffer=max_char_buffer,
                extraction_passes=extraction_passes,
                max_workers=max_workers,
            )
            logger.info("langextract 抽取结果: %s", result)
            return self._to_smartask_result(result)
        except SmartAskError:
            raise
        except Exception as exc:  # noqa: BLE001 - 框架异常统一包装
            logger.error("langextract 抽取失败: %s", exc)
            raise SmartAskError(
                ErrorCode.EXTRACTION_FAILED,
                f"langextract 抽取失败: {exc}",
            ) from exc

    # ---- 结果转换 ----

    def _to_smartask_result(self, result: Any) -> dict[str, Any]:
        """把 langextract AnnotatedDocument 转换为 SmartAsk 兼容 dict。

        转换规则（langextract AnnotatedDocument → SmartAsk 兼容结构）：
        - extraction_class -> cls（实体类型）
        - extraction_text -> name / 证据文本
        - attributes -> attrs
        - char_interval.start_pos/end_pos -> char_start/char_end（附加信息）

        关系类（extraction_class == "关系"）：从 attributes 解析
        from / relation / to；缺失时尝试从 extraction_text 解析。
        """
        extractions = getattr(result, "extractions", None) or []
        entities: list[dict[str, Any]] = []
        relations: list[dict[str, Any]] = []
        concepts: list[dict[str, Any]] = []

        for item in extractions:
            cls = str(getattr(item, "extraction_class", "") or "").strip()
            text = str(getattr(item, "extraction_text", "") or "").strip()
            attrs = dict(getattr(item, "attributes", None) or {})
            char_start: int | None = None
            char_end: int | None = None
            ci = getattr(item, "char_interval", None)
            if ci is not None:
                char_start = getattr(ci, "start_pos", None)
                char_end = getattr(ci, "end_pos", None)

            # 关系类：extraction_class 为「关系」/relation/三元组 等（不区分大小写）
            if cls.strip().lower() in {c.lower() for c in _RELATION_CLASSES}:
                rel = self._relation_from_item(attrs, text)
                if rel is not None:
                    relations.append(rel)
                continue

            # 噪声过滤：extraction_class 是三元组字段名（relation/target/source/extraction_class 等）→ 丢弃
            if cls.strip().lower() in _RELATION_FIELD_NAMES:
                logger.warning("丢弃关系字段噪声实体类: class=%s text=%s", cls, text[:40])
                continue

            if not cls or not text:
                continue
            # canonical_text 作为展示名（若存在），否则用 extraction_text
            name = str(attrs.get("canonical_text") or "").strip() or text
            entity: dict[str, Any] = {
                "name": name,
                "tag": cls,
                "description": None,
                "attributes": self._entity_attributes(attrs),
                "concept": None,
                "synonyms": [],
            }
            if char_start is not None and char_end is not None:
                entity["char_start"] = char_start
                entity["char_end"] = char_end
            entities.append(entity)
            # 实体类型即概念（对齐现有落库：concept 名 = 实体 tag）
            if all(c.get("name") != cls for c in concepts):
                concepts.append({"name": cls, "description": None})

        return {
            "entities": entities,
            "relations": relations,
            "concepts": concepts,
        }

    def _relation_from_item(
        self,
        attrs: dict[str, Any],
        text: str,
    ) -> dict[str, Any] | None:
        """从关系抽取项解析 {from, relation, to}。

        优先取 attributes 的 from/source、relation/relation_type、to/target；
        缺失时从 extraction_text（形如 "源 → 目标"）解析。
        """
        from_name = str(
            attrs.get("from") or attrs.get("source") or ""
        ).strip()
        to_name = str(attrs.get("to") or attrs.get("target") or "").strip()
        rel_name = str(
            attrs.get("relation") or attrs.get("relation_type") or ""
        ).strip()

        if not (from_name and to_name and rel_name):
            arrow = "→"
            if arrow in text:
                head, _, tail = text.partition(arrow)
                if not from_name:
                    from_name = head.strip()
                if not to_name:
                    to_name = tail.strip()
        if not (from_name and to_name and rel_name):
            return None
        return {"from": from_name, "relation": rel_name, "to": to_name}

    def _entity_attributes(self, attrs: dict[str, Any]) -> list[dict[str, Any]]:
        """把 langextract attributes dict 转为 SmartAsk 属性列表。

        canonical_text 为名称元数据，不进入业务属性；值为列表时折叠为逗号串。
        """
        out: list[dict[str, Any]] = []
        for key, value in attrs.items():
            if not key or key == "canonical_text":
                continue
            if value is None:
                continue
            if isinstance(value, list):
                value = "、".join(str(v) for v in value if str(v).strip())
            if isinstance(value, str) and value.strip():
                out.append({"name": key, "value": value.strip(), "type": None})
        return out


lang_extract_client: LangExtractClient = LangExtractClient()
