"""LLM 连接层：OpenAI 兼容客户端，带指数退避重试，失败抛 ModelUnavailableError。"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

from app.core.config import settings
from app.core.exceptions import ModelUnavailableError
from app.core.logging import get_logger
from typing import Any

logger: logging.Logger = get_logger("connectors.llm")

_client: OpenAI | None = None

# 可重试的临时性错误
_RETRYABLE_ERRORS: tuple[type[Exception], ...] = (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    APIError,
)


def _get_client() -> OpenAI:
    """懒加载并返回 OpenAI 兼容客户端单例，失败抛 ModelUnavailableError。"""
    global _client
    if _client is None:
        try:
            _client = OpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=settings.llm_timeout_seconds,
            )
        except Exception as exc:
            logger.error("LLM 客户端创建失败: %s", exc)
            raise ModelUnavailableError(f"LLM 客户端创建失败: {exc}") from exc
    return _client



def _extract_text(content: str | list[Any] | None) -> str:
    """从 OpenAI 响应 content 提取纯文本（兼容新版 SDK 的 content parts 列表）。"""
    if content is None:
        raise ModelUnavailableError("LLM 返回内容为空")
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for part in content:
        if isinstance(part, dict):
            text = part.get("text")
            if isinstance(text, str):
                parts.append(text)
        elif isinstance(part, str):
            parts.append(part)
    return "".join(parts)



class LLMClient:
    """LLM 调用封装：非流式与流式对话，带指数退避重试。"""

    def __init__(self) -> None:
        self._client: OpenAI | None = None

    def _get_client(self) -> OpenAI:
        if self._client is None:
            self._client = _get_client()
        return self._client

    def _backoff_delay(self, attempt: int) -> float:
        """指数退避延迟：base * 2^attempt。"""
        return float(settings.llm_retry_base_seconds * (2**attempt))

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> str:
        """非流式对话，返回模型生成的文本（失败重试后仍失败抛 ModelUnavailableError）。"""
        client = self._get_client()
        last_exc: Exception | None = None
        for attempt in range(settings.llm_retry_max + 1):
            try:
                response = client.chat.completions.create(
                    model=settings.llm_model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                return _extract_text(response.choices[0].message.content)
            except ModelUnavailableError:
                raise
            except _RETRYABLE_ERRORS as exc:
                last_exc = exc
                if attempt < settings.llm_retry_max:
                    delay = self._backoff_delay(attempt)
                    logger.warning("LLM 调用失败（第 %d/%d 次），%.1fs 后重试: %s",
                        attempt + 1, settings.llm_retry_max + 1, delay, exc,
                    )
                    logger.warning(settings.llm_model, settings.llm_base_url, settings.llm_api_key)
                    time.sleep(delay)
        raise ModelUnavailableError(f"LLM 调用失败: {last_exc}") from last_exc

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        on_token: Callable[[str], None],
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> None:
        """流式对话：每个增量 token 通过 on_token 回调下发。

        重试策略与非流式一致；流中断时以已下发内容为准，
        最终失败抛 ModelUnavailableError。
        """
        client = self._get_client()
        last_exc: Exception | None = None
        for attempt in range(settings.llm_retry_max + 1):
            try:
                stream = client.chat.completions.create(
                    model=settings.llm_model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                )
                for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta and delta.content:
                        on_token(_extract_text(delta.content))
                return
            except _RETRYABLE_ERRORS as exc:
                last_exc = exc
                if attempt < settings.llm_retry_max:
                    delay = self._backoff_delay(attempt)
                    logger.warning("LLM 流式调用失败（第 %d/%d 次），%.1fs 后重试: %s",
                        attempt + 1, settings.llm_retry_max + 1, delay, exc,
                    )
                    time.sleep(delay)
        raise ModelUnavailableError(f"LLM 流式调用失败: {last_exc}") from last_exc


llm_client: LLMClient = LLMClient()