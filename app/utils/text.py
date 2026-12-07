"""文本处理工具：规范化、去页码、清理空白。"""
from __future__ import annotations

import re

# 全角标点/符号 → 半角 映射（全角 ASCII 字符由区间转换统一处理）
_FULL_TO_HALF: dict[str, str] = {
    "　": " ",  # 全角空格
    "【": "[", "】": "]",  # 方头括号
    "〔": "[", "〕": "]",  # 空心括号
    "〖": "[", "〗": "]",  # 双括号
    "｛": "{", "｝": "}",
    "￥": "¥",
}

# 纯页码行：如 "12"、"- 12 -"、"·12·"、"第 12 页"
_PAGE_NUMBER_RE = re.compile(r"^\s*(?:[-—–·\.\s]*\d{1,4}[-—–·\.\s]*|第\s*\d+\s*页)\s*$")

# 行首行尾水平空白
_LINE_EDGE_SPACE_RE = re.compile(r"^[ \t\u00a0]+|[ \t\u00a0]+$")

# 行内连续水平空白（不跨行）
_INLINE_SPACE_RE = re.compile(r"[ \t\u00a0]+")


def _full_to_half_char(ch: str) -> str:
    """单个字符全角转半角：全角 ASCII（0xFF01-0xFF5E）统一转换。"""
    code = ord(ch)
    if 0xFF01 <= code <= 0xFF5E:
        return chr(code - 0xFEE0)
    return _FULL_TO_HALF.get(ch, ch)


def normalize_text(text: str) -> str:
    """文本归一化：统一大小写（小写）、全角转半角、括号统一、空白压缩。

    中文内容不受小写化影响；全角数字/字母/标点转为半角，
    括号（（）【】〔〕）统一为半角方括号/圆括号。
    """
    if not text:
        return ""
    text = "".join(_full_to_half_char(ch) for ch in text)
    text = text.lower()
    text = clean_whitespace(text)
    return text.strip()


def strip_page_numbers(text: str) -> str:
    """删除纯页码行（如 "12"、"- 12 -"、"第 12 页"），其余内容保持不变。"""
    if not text:
        return ""
    lines = text.splitlines()
    kept = [line for line in lines if not _PAGE_NUMBER_RE.match(line)]
    return "\n".join(kept)


def clean_whitespace(text: str) -> str:
    """清理空白：全角空格转半角、行内连续空白折叠为单个空格、去除行首尾空白。"""
    if not text:
        return ""
    text = text.replace("　", " ")
    text = _INLINE_SPACE_RE.sub(" ", text)
    lines = [_LINE_EDGE_SPACE_RE.sub("", line) for line in text.splitlines()]
    return "\n".join(lines).strip()
