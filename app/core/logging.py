"""日志配置：按会话/用户/任务追踪的结构化日志。"""
from __future__ import annotations

import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """配置根日志器。"""
    root = logging.getLogger("smartask")
    if root.handlers:
        return
    root.setLevel(level.upper())
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """获取带 smartask 前缀的 logger。"""
    return logging.getLogger(f"smartask.{name}")