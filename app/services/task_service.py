"""任务业务服务：Redis 队列提交 / checkpoint 阶段记录 / 幂等恢复 / 指数退避重试。"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.connectors.redis import get_redis
from app.core.exceptions import InvalidParamsError, SmartAskError
from app.core.logging import get_logger
from app.utils.ids import generate_id
from app.utils.time_utils import now_ms

logger: logging.Logger = get_logger("services.task")

_TASK_QUEUE_KEY = "smartask:task:queue"
_TASK_META_PREFIX = "smartask:task:meta:"
_TASK_STATUS_PREFIX = "smartask:task:status:"
_TASK_CHECKPOINT_PREFIX = "smartask:task:checkpoint:"
_TASK_RETRY_PREFIX = "smartask:task:retry:"
_TASK_STATUS_EXPIRE_SECONDS: int = 7 * 24 * 3600

# 指数退避重试参数
_RETRY_MAX_ATTEMPTS: int = 3
_RETRY_BASE_DELAY_SECONDS: float = 2.0
_RETRY_MAX_DELAY_SECONDS: float = 60.0

_VALID_TASK_TYPES = ("parse", "cut", "extract", "import", "review")


class TaskService:
    """任务域业务服务（幂等 + checkpoint + 指数退避重试）。"""

    def submit(
        self,
        task_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """提交任务到 Redis 队列。

        幂等：payload 携带 idempotency_key 时，若该 key 已有任务则返回既有任务。
        返回 {task_id, status, task_type}。
        """
        if task_type not in _VALID_TASK_TYPES:
            raise InvalidParamsError(f"非法任务类型: {task_type}，应为 {_VALID_TASK_TYPES}")
        if not isinstance(payload, dict):
            raise InvalidParamsError("任务 payload 必须是 dict")
        redis = get_redis()
        if redis is None:
            raise SmartAskError(detail="Redis 不可用，无法提交任务")

        idempotency_key = str(payload.get("idempotency_key") or "")
        if idempotency_key:
            existing = redis.get(f"smartask:task:idem:{idempotency_key}")
            if existing:
                task_id = existing
                return self.get_status(task_id)

        task_id = generate_id("task_")
        meta: dict[str, Any] = {
            "task_id": task_id,
            "task_type": task_type,
            "payload": payload,
            "status": "pending",
            "stage": "submit",
            "attempts": 0,
            "create_time": now_ms(),
            "update_time": now_ms(),
        }
        pipe = redis.pipeline()
        pipe.setex(_TASK_META_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, json.dumps(meta, ensure_ascii=False))
        pipe.setex(_TASK_STATUS_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, "pending")
        pipe.setex(_TASK_CHECKPOINT_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, "submit")
        pipe.rpush(_TASK_QUEUE_KEY, task_id)
        if idempotency_key:
            pipe.setex(f"smartask:task:idem:{idempotency_key}", _TASK_STATUS_EXPIRE_SECONDS, task_id)
        pipe.execute()
        return {
            "task_id": task_id,
            "status": "pending",
            "task_type": task_type,
            "stage": "submit",
        }

    def checkpoint(self, task_id: str, stage: str) -> dict[str, Any]:
        """记录任务执行阶段（幂等：同阶段重复记录不叠加）。

        返回更新后的任务元信息。
        """
        if not stage:
            raise InvalidParamsError("stage 不能为空")
        redis = get_redis()
        if redis is None:
            raise SmartAskError(detail="Redis 不可用，无法记录 checkpoint")
        meta = self._load_meta(redis, task_id)
        if meta is None:
            raise SmartAskError(detail=f"任务不存在: {task_id}")
        meta["stage"] = stage
        meta["status"] = "running"
        meta["update_time"] = now_ms()
        pipe = redis.pipeline()
        pipe.setex(_TASK_META_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, json.dumps(meta, ensure_ascii=False))
        pipe.setex(_TASK_CHECKPOINT_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, stage)
        pipe.setex(_TASK_STATUS_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, "running")
        pipe.execute()
        return meta

    def resume(self, task_id: str) -> dict[str, Any]:
        """恢复任务：从最后 checkpoint 阶段继续。

        幂等：任务已是 done/failed 时不重复执行，直接返回当前状态。
        返回 {task_id, stage, status, message}。
        """
        redis = get_redis()
        if redis is None:
            raise SmartAskError(detail="Redis 不可用，无法恢复任务")
        meta = self._load_meta(redis, task_id)
        if meta is None:
            raise SmartAskError(detail=f"任务不存在: {task_id}")
        stage = meta.get("stage") or "submit"
        status = meta.get("status") or "pending"
        if status in ("done", "failed"):
            return {
                "task_id": task_id,
                "stage": stage,
                "status": status,
                "message": f"任务已处于终态（{status}），无需恢复",
            }
        # 幂等防重：短暂置 running，避免并发重复恢复
        if not redis.set(_TASK_STATUS_PREFIX + task_id, "running", nx=True, ex=_TASK_STATUS_EXPIRE_SECONDS):
            return {
                "task_id": task_id,
                "stage": stage,
                "status": "running",
                "message": "任务已在执行中",
            }
        meta["status"] = "running"
        meta["update_time"] = now_ms()
        redis.setex(_TASK_META_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, json.dumps(meta, ensure_ascii=False))
        redis.setex(_TASK_CHECKPOINT_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, stage)
        return {
            "task_id": task_id,
            "stage": stage,
            "status": "running",
            "message": f"任务从 {stage} 阶段恢复",
        }

    def retry(self, task_id: str) -> dict[str, Any]:
        """重试失败任务（指数退避：delay = base * 2^attempt）。

        任务 attempts 递增；超过 _RETRY_MAX_ATTEMPTS 抛 SmartAskError。
        返回 {task_id, status, attempt, next_retry_after_seconds}。
        """
        redis = get_redis()
        if redis is None:
            raise SmartAskError(detail="Redis 不可用，无法重试任务")
        meta = self._load_meta(redis, task_id)
        if meta is None:
            raise SmartAskError(detail=f"任务不存在: {task_id}")
        attempts = int(meta.get("attempts") or 0)
        if attempts >= _RETRY_MAX_ATTEMPTS:
            raise SmartAskError(detail=f"任务重试次数已达上限（{_RETRY_MAX_ATTEMPTS} 次）: {task_id}")
        attempts += 1
        delay = min(
            _RETRY_BASE_DELAY_SECONDS * (2 ** (attempts - 1)),
            _RETRY_MAX_DELAY_SECONDS,
        )
        meta["attempts"] = attempts
        meta["status"] = "retrying"
        meta["stage"] = meta.get("stage") or "submit"
        meta["update_time"] = now_ms()
        pipe = redis.pipeline()
        pipe.setex(_TASK_META_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, json.dumps(meta, ensure_ascii=False))
        pipe.setex(_TASK_STATUS_PREFIX + task_id, _TASK_STATUS_EXPIRE_SECONDS, "retrying")
        pipe.setex(
            _TASK_RETRY_PREFIX + task_id,
            _TASK_STATUS_EXPIRE_SECONDS,
            json.dumps({"next_retry_at": now_ms() + int(delay * 1000), "attempt": attempts}, ensure_ascii=False),
        )
        # 重新入队
        pipe.rpush(_TASK_QUEUE_KEY, task_id)
        pipe.execute()
        return {
            "task_id": task_id,
            "status": "retrying",
            "attempt": attempts,
            "next_retry_after_seconds": delay,
        }

    def get_status(self, task_id: str) -> dict[str, Any]:
        """查询任务状态与元信息。"""
        redis = get_redis()
        if redis is None:
            raise SmartAskError(detail="Redis 不可用，无法查询任务")
        meta = self._load_meta(redis, task_id)
        if meta is None:
            raise SmartAskError(detail=f"任务不存在: {task_id}")
        stage = meta.get("stage") or "submit"
        status = meta.get("status") or "pending"
        attempts = int(meta.get("attempts") or 0)
        retry_info = redis.get(_TASK_RETRY_PREFIX + task_id)
        next_retry = None
        if retry_info:
            try:
                next_retry = json.loads(retry_info).get("next_retry_at")
            except (TypeError, ValueError):
                next_retry = None
        return {
            "task_id": task_id,
            "task_type": meta.get("task_type"),
            "status": status,
            "stage": stage,
            "attempts": attempts,
            "payload": meta.get("payload"),
            "create_time": meta.get("create_time"),
            "update_time": meta.get("update_time"),
            "next_retry_at": next_retry,
        }

    def _load_meta(self, redis: Any, task_id: str) -> dict[str, Any] | None:
        """读取任务元信息 JSON。"""
        raw = redis.get(_TASK_META_PREFIX + task_id)
        if not raw:
            return None
        try:
            meta = json.loads(raw)
            return meta if isinstance(meta, dict) else None
        except (TypeError, ValueError):
            logger.warning("任务元信息损坏: task_id=%s", task_id)
            return None
