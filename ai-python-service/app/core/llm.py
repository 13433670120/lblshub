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

import time
from collections.abc import Iterator
from functools import lru_cache

from openai import OpenAI

from app.config import get_settings
from app.utils import tracing


class LLMClient:
    """OpenAI 兼容协议的统一 LLM 客户端（可插拔）。

    - api_key / base_url 在创建连接时固定（切换供应商需重启服务）。
    - model / temperature / max_tokens / timeout 每次调用时从 ``get_settings()`` 现取，
      改 config.yaml 即时生效（第 6 轮「配置化全面落地」）。
    - 每次调用记录 llm 阶段耗时 + token 用量到当前 trace（第 6 轮可观测）。
    """

    def __init__(self) -> None:
        cfg = get_settings().llm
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
        cfg = get_settings().llm
        with tracing.span("llm") as meta:
            resp = self._client.chat.completions.create(
                model=cfg.model,
                messages=messages,
                temperature=temperature if temperature is not None else cfg.temperature,
                max_tokens=max_tokens if max_tokens is not None else cfg.max_tokens,
                stream=False,
                timeout=cfg.timeout,
            )
            meta["model"] = cfg.model
        usage = getattr(resp, "usage", None)
        tracing.record_tokens(
            prompt=getattr(usage, "prompt_tokens", 0) or 0,
            completion=getattr(usage, "completion_tokens", 0) or 0,
            total=getattr(usage, "total_tokens", 0) or 0,
        )
        return (resp.choices[0].message.content or "") if resp.choices else ""

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """流式对话，逐段 yield 增量文本（供第 4 轮 SSE 推送给前端）。

        开启 ``stream_options={"include_usage": True}`` 拿到末尾 usage 块，
        流结束后记录 llm 耗时与 token 用量（生成器被完整消费时才执行到循环后的代码）。
        """
        cfg = get_settings().llm
        t0 = time.perf_counter()
        usage = None
        stream = self._client.chat.completions.create(
            model=cfg.model,
            messages=messages,
            temperature=temperature if temperature is not None else cfg.temperature,
            max_tokens=max_tokens if max_tokens is not None else cfg.max_tokens,
            stream=True,
            stream_options={"include_usage": True},
            timeout=cfg.timeout,
        )
        for chunk in stream:
            # usage 块：choices 为空，chunk.usage 有值（流结束前最后一个 chunk）
            u = getattr(chunk, "usage", None)
            if u is not None:
                usage = u
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
        # 生成器耗尽后记录耗时与用量（提前中断不会走到这里，属可接受的边界）
        tracing.record_stage("llm", (time.perf_counter() - t0) * 1000, model=cfg.model)
        if usage is not None:
            tracing.record_tokens(
                prompt=getattr(usage, "prompt_tokens", 0) or 0,
                completion=getattr(usage, "completion_tokens", 0) or 0,
                total=getattr(usage, "total_tokens", 0) or 0,
            )


@lru_cache
def get_llm_client() -> LLMClient:
    """返回全局唯一 LLMClient（惰性初始化，避免重复创建连接）。"""
    return LLMClient()
