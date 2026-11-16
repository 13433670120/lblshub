"""LLM 降级（第 7 轮工程治理 - 稳定性）。

LLM 超时 / 报错时自动降级返回可用结果，保证接口不抛 500（遵守 stage-3 第 7 轮要求）：
「LLM 降级后仍返回可用结果（检索结果 / 兜底提示）」。

降级策略按链路类型区分：

- 检索类链路（knowledge_qa / summary）：返回「说明 + 检索到的相关片段」，用户仍能拿到有用信息。
- 生成类链路（log_generate / api_doc）：返回兜底提示（无检索结果可用）。
- 代码分析（code_analysis）：返回兜底提示（其历史报错 related_errors 仍由响应单独携带）。
- 控制面 LLM 调用（意图分类 / 报错元信息提取）：失败回退到确定性兜底
  （router.fallback_type / 正则 error_type），不因 LLM 抖动导致整请求 500。

降级触发时记录一条 ``fallback`` 阶段（含异常类型）到 trace，与第 6 轮可观测打通：
一次请求能看出「llm 阶段超时 -> fallback 阶段触发」的完整因果链。

熔断（见 ``app/utils/circuit_breaker.py``）：LLM 连续失败达到阈值后短路跳过 LLM 直接降级
（快失败），避免 LLM 整体故障时每个请求白等 timeout；冷却后放一个探测验证恢复。

开关：``fallback.enabled=false`` 时直接透传异常（便于测试真实失败路径 / 压测定位）。
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from contextvars import ContextVar

from openai import (
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
)

from app.config import get_settings
from app.core.llm import get_llm_client
from app.utils import circuit_breaker
from app.utils import tracing

logger = logging.getLogger(__name__)

# 永久 / 配置错误：需人工修复、重试无意义 —— 降级 + error 告警，但不参与熔断计数
_AUTH_ERRORS = (AuthenticationError, PermissionDeniedError)   # 401/403 认证/权限
_BAD_REQUEST_ERRORS = (BadRequestError, NotFoundError)        # 400/404 参数/模型配置错

# 「本次 compute 是否发生过降级」标记，用 ContextVar（而非全局 / threading.local）。
# 用途：缓存层（app.utils.cache）据此跳过对降级结果的缓存——降级结果（兜底提示）不应被缓存，
# 否则 LLM 恢复后，TTL 内仍会返回旧的兜底内容。
# 为什么用 ContextVar：它在「同步线程池」（每个线程独立 context）与「async 协程」
# （每个 task 独立 context）下都按请求隔离；threading.local 只在多线程下隔离，
# 未来若端点改成 async def（单线程事件循环），threading.local 会跨协程串标记。
_degraded_var: ContextVar[bool] = ContextVar("fallback_degraded", default=False)


def reset_degraded() -> None:
    """在每次 compute 开始前调用，清空降级标记（新一次结果生成从「未降级」状态起步）。"""
    _degraded_var.set(False)


def mark_degraded() -> None:
    """LLM 调用失败时置位；同一次 compute 内任一 LLM 调用失败都会使标记保持为 True（粘性）。"""
    _degraded_var.set(True)


def is_degraded() -> bool:
    """返回当前 compute 是否发生过降级（供缓存层判断是否跳过写缓存）。"""
    return _degraded_var.get()


def _note(chat_type: str) -> str:
    """按链路类型返回对应兜底话术（话术外置在 config.yaml）。"""
    cfg = get_settings().fallback
    if chat_type in ("knowledge_qa", "summary"):
        return cfg.retrieval_note
    if chat_type == "code_analysis":
        return cfg.analysis_note
    return cfg.generation_note


def try_llm(
    messages: list[dict],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> tuple[str | None, Exception | None]:
    """调用 LLM：成功返回 ``(text, None)``，失败返回 ``(None, exc)``，不抛异常。

    是降级的底层核心，供两类场景复用：

    - 内容生成（经 :func:`call_llm` 包装）：失败后换成检索结果 / 兜底提示。
    - 控制面调用（意图分类 / 报错元信息提取）：失败后换成确定性兜底。

    熔断（第 7 轮稳定性增强）：连续失败达到阈值后短路跳过 LLM 直接降级（快失败），
    冷却后放一个探测验证恢复；成功清零连续失败计数。
    """
    if not get_settings().fallback.enabled:
        # 降级关闭：直接调用，异常上抛（用于测试真实失败路径）
        return get_llm_client().chat(messages, temperature=temperature, max_tokens=max_tokens), None

    breaker = circuit_breaker.get_circuit_breaker()
    if breaker is not None and not breaker.allow():
        # 熔断打开：短路跳过 LLM，直接降级（不等待 timeout）
        logger.warning("LLM 熔断打开，短路跳过调用直接降级")
        tracing.record_stage("fallback", 0, reason="circuit_open")
        mark_degraded()
        return None, None

    try:
        text = get_llm_client().chat(messages, temperature=temperature, max_tokens=max_tokens)
        if breaker is not None:
            breaker.record_success()
        return text, None
    except _AUTH_ERRORS as exc:  # noqa: BLE001 - 降级点，但记 error + alert（需人工处理）
        logger.error("LLM 认证/权限错误（需人工处理），本次降级：%s", exc)
        tracing.record_stage("fallback", 0, reason=type(exc).__name__, alert="auth")
        mark_degraded()
        return None, exc  # 永久错误不熔断计数（重试无意义）
    except _BAD_REQUEST_ERRORS as exc:  # noqa: BLE001 - 降级点，但记 error + alert（疑似 bug）
        logger.error("LLM 请求/配置错误（疑似 bug），本次降级：%s", exc)
        tracing.record_stage("fallback", 0, reason=type(exc).__name__, alert="bad_request")
        mark_degraded()
        return None, exc  # 永久错误不熔断计数
    except Exception as exc:  # noqa: BLE001 - 临时故障/未知异常：降级 + 熔断计数
        logger.warning("LLM 调用失败，触发降级：%s", exc)
        tracing.record_stage("fallback", 0, reason=type(exc).__name__)
        mark_degraded()
        if breaker is not None:
            breaker.record_failure()
        return None, exc


def fallback_from_retrieval(docs: list[dict], note: str | None = None) -> str:
    """把检索结果拼成降级回复：说明 + 带编号的相关片段（格式与引用上下文一致）。"""
    note = note or get_settings().fallback.retrieval_note
    if not docs:
        return note + "\n\n（暂无检索结果）"
    body = "\n".join(f"[{i}] {d.get('document') or ''}" for i, d in enumerate(docs, start=1))
    return f"{note}\n\n{body}"


def fallback_text(chat_type: str) -> str:
    """生成类 / 分析类链路的兜底提示（无检索结果可用时）。"""
    return _note(chat_type)


def call_llm(
    chat_type: str,
    messages: list[dict],
    *,
    retrieval_docs: list[dict] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """非流式调用 LLM，失败时降级返回可用结果（不抛异常）。

    ``retrieval_docs`` 非 None 表示检索类链路：降级时把检索结果作为回复返回；
    否则返回对应链路的兜底提示。成功时行为与直接 ``LLMClient.chat`` 完全一致。
    """
    text, _ = try_llm(messages, temperature=temperature, max_tokens=max_tokens)
    if text is not None:
        return text
    if retrieval_docs is not None:
        return fallback_from_retrieval(retrieval_docs)
    return fallback_text(chat_type)


def stream_with_fallback(chat_type: str, token_iter: Iterator[str]) -> Iterator[str]:
    """流式降级：逐段透传 LLM token，流中断时补一条提示（不抛异常）。

    若 LLM 已生成部分内容后中断，只追加提示、不覆盖已有内容；
    若流尚未产出任何内容即失败，提示成为用户唯一可见的降级回复。
    """
    if not get_settings().fallback.enabled:
        yield from token_iter
        return
    try:
        yield from token_iter
    except Exception as exc:  # noqa: BLE001 - 流式中断降级
        logger.warning("LLM 流式中断（chat_type=%s），补降级提示：%s", chat_type, exc)
        tracing.record_stage("fallback", 0, reason=type(exc).__name__)
        yield get_settings().fallback.stream_note
