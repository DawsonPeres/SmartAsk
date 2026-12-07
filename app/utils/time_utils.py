"""时间工具：毫秒时间戳与时长格式化。"""
from __future__ import annotations

import time


def now_ms() -> int:
    """当前 Unix 时间戳（毫秒）。"""
    return int(time.time() * 1000)


def format_duration_ms(ms: int | float) -> str:
    """格式化毫秒时长为人类可读文本。

    例：500 -> "500ms"；1500 -> "1.5s"；
    90000 -> "1m 30s"；3661000 -> "1h 1m 1s"
    """
    ms = int(ms)
    if ms < 1000:
        return f"{ms}ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(int(seconds), 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins}m {secs}s"
