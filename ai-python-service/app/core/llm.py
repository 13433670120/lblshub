"""可插拔 LLM 客户端封装。

基于 OpenAI 兼容协议统一对外暴露两个能力：``chat``（非流式）与 ``stream_chat``（流式）。
切换 DeepSeek / Claude 或其他 OpenAI 兼容模型只需改 .env / config.yaml，
业务代码（services / workflow）不感知具体供应商（遵守「LLM 可插拔」要求）。

用法：
    from app.core.llm import get_llm_client

    llm = get_llm_client()
    answer = llm.chat([{"role": "user", "content": "你好"}])

    for token in llm.stream_chat([{"role": "user", "content": "你好"}]):
        print(token, end="")
"""
from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from openai import OpenAI

from app.config import get_settings


class LLMClient:
    """OpenAI 兼容协议的统一 LLM 客户端（可插拔）。"""

    def __init__(self) -> None:
        cfg = get_settings().llm
        self._model = cfg.model
        self._temperature = cfg.temperature
        self._max_tokens = cfg.max_tokens
        self._timeout = cfg.timeout
        # api_key 缺失时用占位符构造（便于本地单测），openai SDK 对空字符串 api_key 可能在初始化时就抛异常
        self._client = OpenAI(
            api_key=cfg.api_key or "EMPTY",
            base_url=cfg.base_url,
            timeout=cfg.timeout,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """非流式对话，返回完整回复文本。"""
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=temperature if temperature is not None else self._temperature,
            max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
            stream=False,
        )
        return (resp.choices[0].message.content or "") if resp.choices else ""

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """流式对话，逐段 yield 增量文本（供第 4 轮 SSE 推送给前端）。"""
        stream = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            temperature=temperature if temperature is not None else self._temperature,
            max_tokens=max_tokens if max_tokens is not None else self._max_tokens,
            stream=True,
        )
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content


@lru_cache
def get_llm_client() -> LLMClient:
    """返回全局唯一 LLMClient（惰性初始化，避免重复创建连接）。"""
    return LLMClient()
