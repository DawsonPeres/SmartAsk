"""意图识别服务：规则前置 + LLM Few-shot 分类 + 多意图拆分。

识别策略（优先级从高到低）：
1. 规则前置：闲聊（问候/寒暄）、故障码查询、领域关键词等直接命中即返回，
   不消耗 LLM（确定性规则，置信度 >= 0.9）；
2. LLM Few-shot 主路径：Few-shot 分类到 IntentCode 枚举，输出 JSON；
3. 置信度 < 0.75 时返回 needs_confirmation=True（需用户确认，由工作流挂起等待
   confirm_intent 恢复）；
4. 多意图问题（且/并且/同时/还有/以及或分号连接）拆分为多个子问题分别分类。
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.connectors.llm import LLMClient, llm_client
from app.core.constants import IntentCode
from app.core.logging import get_logger

logger = get_logger("services.intent")

# 意图编码 -> 中文名称
INTENT_NAMES: dict[str, str] = {
    IntentCode.FAULT_EMERGENCY.value: "故障应急",
    IntentCode.COMPONENTS.value: "部件结构",
    IntentCode.MAINTENANCE_OPERATION.value: "检修运用",
    IntentCode.MANAGEMENT_PROCESS.value: "管理流程",
    IntentCode.SYSTEM_OPERATION.value: "信息化系统操作",
    IntentCode.COMPONENT_OPERATING.value: "设备工装操作",
    IntentCode.CHITCHAT.value: "普通问答",
}

# 需用户确认的置信度阈值
CONFIRM_THRESHOLD: float = 0.75

# 规则前置：闲聊（问候/寒暄/致谢等，整句匹配）
_CHITCHAT_RE = re.compile(
    r"^\s*(?:你好|您好|嗨|哈喽|hi|hello|hey|在吗|谢谢|感谢|再见|拜拜|辛苦[了你]?|早上好|下午好|晚上好|好的|嗯|ok)[!！?？。.~～、]*\s*$",
    re.IGNORECASE,
)

# 规则前置：故障码/异常码查询
_FAULT_CODE_RE = re.compile(
    r"(?:故障|错误|异常|报警)[^。？?]{0,12}(?:码|代码|编码|含义|意思|是什么|多少)"
    r"|(?:查|查询|看)[^。？?]{0,8}(?:码|代码|编码)"
)

# 领域关键词规则（按优先级从高到低；多条命中时首条为主意图，其余进入候选）
_KEYWORD_RULES: list[tuple[str, str]] = [
    (IntentCode.FAULT_EMERGENCY.value, r"故障|应急|报警|异常|失效|失灵|跳闸|过载|冒烟|无法启动|不工作|停机|事故|隐患"),
    (IntentCode.COMPONENTS.value, r"部件|结构|组成|零件|构成|装配|拆装|内部|构造"),
    (IntentCode.MAINTENANCE_OPERATION.value, r"检修|保养|维护|维修|更换|清洗|润滑|试验|运用|作业|检查|标准"),
    (IntentCode.SYSTEM_OPERATION.value, r"系统|信息化|软件|登录|账号|界面|菜单|按钮|报表|导出|平台"),
    (IntentCode.COMPONENT_OPERATING.value, r"设备|工装|操作|使用|开启|关闭|设置|调试|参数"),
    (IntentCode.MANAGEMENT_PROCESS.value, r"管理|流程|制度|审批|规程|规定|办法|申请"),
]

# 多意图问题拆分连接词
_SPLIT_RE = re.compile(r"[；;。]|且|并且|同时|还有|以及|另外")

# LLM Few-shot 分类系统提示词
_SYSTEM_PROMPT: str = (
    "你是一个轨道交通（铁路/城轨车辆）检修问答系统的意图分类器。"
    "可选意图编码：\n"
    "- fault_emergency：故障应急（故障、报警、应急处置）\n"
    "- components：部件结构（部件组成、结构原理）\n"
    "- maintenance_operation：检修运用（检修工艺、保养、维修作业）\n"
    "- management_process：管理流程（管理制度、审批流程）\n"
    "- system_operation：信息化系统操作（软件/平台操作）\n"
    "- component_operating：设备工装操作（设备/工装使用）\n"
    "- chitchat：普通问答（闲聊、非技术问题）\n"
    "只输出一个 JSON 对象（不要 Markdown 代码块）：\n"
    '{"intent_code": "<编码>", "confidence": 0.0~1.0, '
    '"alternative_intents": [{"intent_code": "<编码>", "confidence": 0.0~1.0}], '
    '"reasoning": "一句话分类依据"}\n'
    "若问题包含多个子问题，选择最主要的一个作为 intent_code，其余放入 alternative_intents。"
)

# Few-shot 样例（question, 期望分类 JSON）
_FEW_SHOT_EXAMPLES: list[tuple[str, str]] = [
    (
        "列车制动系统出现故障，如何应急处理？",
        '{"intent_code": "fault_emergency", "confidence": 0.97, '
        '"alternative_intents": [{"intent_code": "maintenance_operation", "confidence": 0.55}], '
        '"reasoning": "描述制动系统故障并询问应急处理，属故障应急。"}',
    ),
    (
        "转向架由哪些主要部件组成？",
        '{"intent_code": "components", "confidence": 0.95, "alternative_intents": [], '
        '"reasoning": "询问部件组成结构，属部件结构。"}',
    ),
    (
        "受电弓的检修周期和保养标准是什么？",
        '{"intent_code": "maintenance_operation", "confidence": 0.94, '
        '"alternative_intents": [{"intent_code": "components", "confidence": 0.5}], '
        '"reasoning": "询问检修周期与保养标准，属检修运用。"}',
    ),
    (
        "设备故障报修的审批流程是怎样的？",
        '{"intent_code": "management_process", "confidence": 0.93, "alternative_intents": [], '
        '"reasoning": "询问审批流程，属管理流程。"}',
    ),
    (
        "怎么在信息管理系统里导出检修报表？",
        '{"intent_code": "system_operation", "confidence": 0.95, "alternative_intents": [], '
        '"reasoning": "询问系统操作，属信息化系统操作。"}',
    ),
    (
        "如何使用液压压装机压装轴承？",
        '{"intent_code": "component_operating", "confidence": 0.94, "alternative_intents": [], '
        '"reasoning": "询问设备工装使用方法，属设备工装操作。"}',
    ),
]


class IntentService:
    """意图识别服务。"""

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm: LLMClient = llm or llm_client

    # ---------- 对外接口 ----------
    def recognize(self, question: str, knowledge_id: int | str | None = None) -> dict[str, Any]:
        """识别问题意图，返回 {intent_code, intent_name, confidence, alternative_intents, reasoning, ...}。"""
        question = (question or "").strip()
        if not question:
            return self._result(IntentCode.CHITCHAT.value, 1.0, [], "空问题按普通问答处理", source="rule")
        rule = self._match_rule(question)
        if rule is not None:
            return rule
        parts = self._split_questions(question)
        if len(parts) > 1:
            return self._recognize_multiple(parts, knowledge_id)
        return self._recognize_single(question, knowledge_id)

    def confirm_intent(self, intent_code: str, supplement: str | None = None) -> dict[str, Any]:
        """用户确认/修正意图，返回确认后的意图对象。"""
        code = intent_code if intent_code in INTENT_NAMES else IntentCode.CHITCHAT.value
        return {
            "intent_code": code,
            "intent_name": INTENT_NAMES[code],
            "confidence": 1.0,
            "alternative_intents": [],
            "reasoning": f"用户确认意图：{INTENT_NAMES[code]}" + (f"；补充说明：{supplement}" if supplement else ""),
            "needs_confirmation": False,
            "confirmed": True,
            "supplement": supplement,
            "source": "user_confirm",
        }

    def list(self) -> list[dict[str, Any]]:
        """返回全部意图编码与名称（供前端展示候选意图）。"""
        return [
            {"intent_code": code, "intent_name": name}
            for code, name in INTENT_NAMES.items()
        ]

    # ---------- 规则前置 ----------
    def _match_rule(self, question: str) -> dict[str, Any] | None:
        if _CHITCHAT_RE.match(question):
            return self._result(IntentCode.CHITCHAT.value, 0.95, [], "命中闲聊规则（问候/寒暄/致谢）", source="rule")
        if _FAULT_CODE_RE.search(question):
            return self._result(IntentCode.FAULT_EMERGENCY.value, 0.92, [], "命中故障码/异常码查询规则", source="rule")
        matched: list[tuple[str, str]] = []
        for code, pattern in _KEYWORD_RULES:
            if re.search(pattern, question):
                matched.append((code, pattern))
        if not matched:
            return None
        primary = matched[0][0]
        alternatives = [
            {"intent_code": code, "intent_name": INTENT_NAMES[code], "confidence": 0.8}
            for code, _ in matched[1:3]
        ]
        return self._result(
            primary,
            confidence=0.9,
            alternatives=alternatives,
            reasoning=f"命中领域关键词规则，候选：{'、'.join(INTENT_NAMES[c] for c, _ in matched)}",
            source="rule",
        )

    # ---------- LLM 主路径 ----------
    def _recognize_single(self, question: str, knowledge_id: int | str | None) -> dict[str, Any]:
        messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
        for q, a in _FEW_SHOT_EXAMPLES:
            messages.append({"role": "user", "content": q})
            messages.append({"role": "assistant", "content": a})
        messages.append({"role": "user", "content": f"问题：{question}"})
        try:
            text = self._llm.chat_completion(messages, temperature=0.0, max_tokens=400)
            parsed = self._parse_json(text)
        except Exception as exc:  # noqa: BLE001 - LLM 不可用时降级规则
            logger.warning("意图 LLM 分类失败，回退规则: %s", exc)
            rule = self._match_rule(question)
            return rule or self._result(IntentCode.CHITCHAT.value, 0.5, [], "LLM 不可用，规则未命中，按普通问答处理", source="fallback")
        if not parsed:
            rule = self._match_rule(question)
            return rule or self._result(IntentCode.CHITCHAT.value, 0.5, [], "LLM 输出无法解析，规则未命中，按普通问答处理", source="fallback")
        code = str(parsed.get("intent_code") or "").strip()
        if code not in INTENT_NAMES:
            rule = self._match_rule(question)
            return rule or self._result(IntentCode.CHITCHAT.value, 0.5, [], "LLM 输出意图编码无效，按普通问答处理", source="fallback")
        confidence = self._clamp_confidence(parsed.get("confidence"))
        alternatives: list[dict[str, Any]] = []
        for alt in parsed.get("alternative_intents") or []:
            alt_code = str(alt.get("intent_code") or "").strip() if isinstance(alt, dict) else ""
            if alt_code in INTENT_NAMES and alt_code != code:
                alternatives.append(
                    {"intent_code": alt_code, "intent_name": INTENT_NAMES[alt_code], "confidence": self._clamp_confidence(alt.get("confidence"))}
                )
        reasoning = str(parsed.get("reasoning") or "").strip() or f"LLM Few-shot 分类，主意图：{INTENT_NAMES[code]}"
        return self._result(code, confidence, alternatives[:3], reasoning, source="llm")

    # ---------- 多意图拆分 ----------
    def _split_questions(self, question: str) -> list[str]:
        parts = [p.strip(" 　，,、") for p in _SPLIT_RE.split(question)]
        return [p for p in parts if len(p) >= 3]

    def _recognize_multiple(self, parts: list[str], knowledge_id: int | str | None) -> dict[str, Any]:
        results = [self._recognize_single(p, knowledge_id) for p in parts]
        primary = results[0]
        alternatives: list[dict[str, Any]] = []
        for r in results[1:]:
            code = r["intent_code"]
            if code != primary["intent_code"] and not any(a["intent_code"] == code for a in alternatives):
                alternatives.append({"intent_code": code, "intent_name": r["intent_name"], "confidence": r["confidence"]})
        confidence = min([r["confidence"] for r in results] + [1.0])
        reasoning = f"问题拆分为 {len(parts)} 个子问题分别分类；主意图：{primary['intent_name']}"
        result = self._result(primary["intent_code"], confidence, alternatives[:3], reasoning, source="llm")
        result["split_questions"] = parts
        result["sub_results"] = results
        return result

    # ---------- 工具 ----------
    def _result(
        self,
        code: str,
        confidence: float,
        alternatives: list[dict[str, Any]],
        reasoning: str,
        source: str,
    ) -> dict[str, Any]:
        return {
            "intent_code": code,
            "intent_name": INTENT_NAMES[code],
            "confidence": self._clamp_confidence(confidence),
            "alternative_intents": alternatives,
            "reasoning": reasoning,
            "needs_confirmation": confidence < CONFIRM_THRESHOLD,
            "source": source,
        }

    def _clamp_confidence(self, value: Any) -> float:
        try:
            confidence = float(value)
        except (TypeError, ValueError):
            confidence = 0.5
        return max(0.0, min(1.0, confidence))

    def _parse_json(self, text: str) -> dict[str, Any] | None:
        text = (text or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
            text = re.sub(r"\n?```$", "", text).strip()
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
            return data if isinstance(data, dict) else None
        except Exception:  # noqa: BLE001
            return None