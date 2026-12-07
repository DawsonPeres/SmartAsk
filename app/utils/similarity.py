"""文本相似度工具：编辑距离、Jaccard 相似度、归一化编辑距离比。"""
from __future__ import annotations

from collections.abc import Sequence


def edit_distance(a: str, b: str) -> int:
    """编辑距离（Levenshtein）：将 a 转为 b 所需的最少插入/删除/替换操作数。

    使用滚动数组，空间复杂度 O(min(len(a), len(b)))。
    """
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    # 保证 b 为较短串，减小滚动数组长度
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        curr = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def jaccard_similarity(a: Sequence[str], b: Sequence[str]) -> float:
    """Jaccard 相似度：交集大小 / 并集大小（0.0 ~ 1.0）。

    入参为元素序列（如分词后的 token 列表）；两者均空时返回 1.0。
    """
    set_a = set(a)
    set_b = set(b)
    union = set_a | set_b
    if not union:
        return 1.0
    return len(set_a & set_b) / len(union)


def levenshtein_ratio(a: str, b: str) -> float:
    """归一化编辑距离相似度：1 - dist / max(len(a), len(b))（0.0 ~ 1.0）。"""
    if not a and not b:
        return 1.0
    dist = edit_distance(a, b)
    max_len = max(len(a), len(b))
    return 1.0 - dist / max_len
