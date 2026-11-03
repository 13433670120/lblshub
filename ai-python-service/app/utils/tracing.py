"""traceId 全链路追踪（第 6 轮工程治理 - 可观测）。

用 ``contextvars`` 把「一次请求」的唯一 traceId 与各阶段耗时 / 召回条数 / token 用量
串起来，请求结束时以 JSON 结构化日志输出——按 traceId 即可还原一次请求的全链路耗时。

职责边界（遵守 stage-3 第 6 轮 + CLAUDE.md 分层约束）：

- Python 侧只产出结构化 trace 日志，不直接写业务库 ``ai_chat_record``（落库由阶段四 Java 完成）。
- traceId 优先复用上游（阶段四 Java）通过 ``X-Trace-Id`` 请求头传入的 id，未传则本地生成，
  保证一次请求一个 id、贯穿 Java→Python 全链路。

并发安全：trace 存于 ``ContextVar``，不同请求（协程 / 线程）各自持有独立副本，
LLM / 检索等共享单例在任意深度调用 ``get_trace()`` 都能取到当前请求对应的 trace，
不会串号。所有 ``record_*`` 在无 trace 上下文时静默 no-op（脚本直接调 LLM 不报错）。

用法：
    from app.utils import tracing

    trace = tracing.new_trace()                 # 请求开始（FastAPI 中间件调用）
    with tracing.span("llm"):                   # 计时一个阶段
        ...
    tracing.record_tokens(prompt=10, completion=50, total=60)
    tracing.emit_trace()                        # 请求结束，输出结构化 JSON 日志
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

# 专用 logger：由 app.core.logging 挂「纯 message」的 JSON 格式 handler，
# 让 trace 日志以一行一 JSON 的形式输出，便于机器按 trace_id 检索、聚合。
trace_logger = logging.getLogger("app.trace")

# 当前请求的 trace（ContextVar 保证请求级隔离，不被并发请求串扰）
_TRACE_VAR: ContextVar["Trace | None"] = ContextVar("trace", default=None)


@dataclass
class Stage:
    """一个阶段的耗时记录（名称 + 毫秒 + 附加字段，如召回条数 / 模型名）。"""

    name: str
    duration_ms: float
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Trace:
    """一次请求的全链路追踪对象。"""

    trace_id: str
    started_at: float                     # perf_counter 起点，用于算总耗时
    chat_type: str = ""                   # 命中的链路类型（意图分类 / 显式指定后回填）
    stages: list[Stage] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=lambda: {"prompt": 0, "completion": 0, "total": 0})
    emitted: bool = False                 # 是否已输出日志（防重复 emit）

    def record_stage(self, name: str, duration_ms: float, **meta) -> None:
        """追加一个阶段（同名阶段可多次出现，如 code_analysis 两次 LLM 调用）。"""
        self.stages.append(Stage(name=name, duration_ms=round(duration_ms, 2), meta=meta))

    def add_tokens(self, prompt: int = 0, completion: int = 0, total: int = 0) -> None:
        """累计 token 用量（一次请求可能多次 LLM 调用，全部相加）。"""
        self.tokens["prompt"] += int(prompt or 0)
        self.tokens["completion"] += int(completion or 0)
        self.tokens["total"] += int(total or 0)

    def to_dict(self) -> dict[str, Any]:
        """导出最终 traceInfo（供结构化日志 / 阶段四落库 traceInfo 字段）。"""
        return {
            "trace_id": self.trace_id,
            "chat_type": self.chat_type,
            "duration_ms": round((time.perf_counter() - self.started_at) * 1000, 2),
            "tokens": self.tokens,
            "stages": [
                {"name": s.name, "duration_ms": s.duration_ms, **s.meta}
                for s in self.stages
            ],
        }


def new_trace(chat_type: str = "") -> Trace:
    """开始一次请求的追踪：生成唯一 traceId 并写入当前上下文。"""
    trace = Trace(trace_id=uuid.uuid4().hex[:16], started_at=time.perf_counter(), chat_type=chat_type)
    _TRACE_VAR.set(trace)
    return trace


def get_trace() -> Trace | None:
    """取当前请求的 trace（无上下文返回 None）。"""
    return _TRACE_VAR.get()


def set_chat_type(chat_type: str) -> None:
    """回填本次请求最终命中的链路类型（意图路由 / 显式 chatType 解析后调用）。"""
    trace = get_trace()
    if trace is not None:
        trace.chat_type = chat_type


@contextmanager
def span(name: str):
    """计时一个阶段的上下文管理器。

    用法：``with span("llm") as meta: meta["model"] = "deepseek-chat"``，
    退出时把耗时与 meta 一并写入当前 trace。无 trace 上下文时仍 yield 一个空 dict
    （调用方可安全地 ``meta["x"] = ...``），只是最终不记录，保证脚本直连 LLM 不报错。
    """
    trace = get_trace()
    if trace is None:
        yield {}
        return
    t0 = time.perf_counter()
    meta: dict[str, Any] = {}
    try:
        yield meta
    finally:
        trace.record_stage(name, (time.perf_counter() - t0) * 1000, **meta)


def record_stage(name: str, duration_ms: float, **meta) -> None:
    """直接记录一个阶段的耗时（用于流式生成器结束后这类不便用 ``with`` 的场景）。"""
    trace = get_trace()
    if trace is not None:
        trace.record_stage(name, duration_ms, **meta)


def record_tokens(prompt: int = 0, completion: int = 0, total: int = 0) -> None:
    """累计 token 用量（由 LLMClient 在每次 LLM 调用后调用）。"""
    trace = get_trace()
    if trace is not None:
        trace.add_tokens(prompt, completion, total)


def record_retrieval(
    timings: dict[str, float],
    recall_count: int = 0,
    vector_hits: int = 0,
    bm25_hits: int = 0,
) -> None:
    """记录一次检索的阶段耗时（含 embed / vector_recall / bm25_recall / fusion / rerank 子耗时）与召回条数。"""
    trace = get_trace()
    if trace is None:
        return
    meta: dict[str, Any] = {
        "recall_count": recall_count,
        "vector_hits": vector_hits,
        "bm25_hits": bm25_hits,
    }
    for key, value in (timings or {}).items():
        meta[f"{key}_ms"] = value
    trace.record_stage("retrieval", sum((timings or {}).values()), **meta)


def emit_trace(trace: Trace | None = None) -> None:
    """输出一次请求的结构化 JSON trace 日志（幂等：同一 trace 只输出一次）。"""
    trace = trace or get_trace()
    if trace is None or trace.emitted:
        return
    trace.emitted = True
    trace_logger.info("%s", json.dumps(trace.to_dict(), ensure_ascii=False))
