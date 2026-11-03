"""LangGraph 意图路由 + 统一编排（第 4B 轮）。

把 4A 轮 5 条功能链路（services 层纯函数）编排成一张状态图：

    START -> classify（未显式指定 chatType 时 LLM 分类）
          -> route（条件边按意图分流）
          -> knowledge_qa / summary / log_generate / code_analysis / api_doc（5 个链路节点）
          -> END

设计要点（遵守 stage-3 第 4B 轮要求）：

- LangGraph 只做编排；混合检索 / RRF / 重排保持第 3 轮手写实现，不依赖 LangChain 一键封装。
- 图节点只调用 4A 轮 services 层函数，不重复业务逻辑。
- 检索结果（文档 + score + source）由 services 折叠进 ``citations``；``docs`` 作为
  检索中间产物字段保留，供第 6 轮可观测（召回条数 / 耗时落库）时补全。

对外入口：

- ``run_chat(state)``：非流式，走完整 ``graph.invoke``，返回归一化 ``ChatOutcome``。
- ``stream_chat(state)``：流式。意图分类复用与 graph classify 节点相同的
  ``classify_intent``（显式 chatType 直连），再按类型分派到对应链路的 ``stream_*``
  函数。token 是增量迭代器，天生不适合塞进 LangGraph 节点状态，故流式在路由后由
  编排层直接驱动，不再把生成器塞回 state。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.schemas.chat import ChatType
from app.services import api_doc, code_analysis, knowledge_qa, log_generate, summary
from app.utils import tracing
from app.workflow.router import classify_intent


def _merge_timings(current: dict | None, update: dict | None) -> dict:
    """``timings`` 通道的自定义 reducer：跨节点合并各阶段耗时（同 key 后写覆盖）。"""
    merged = dict(current or {})
    merged.update(update or {})
    return merged


class GraphState(TypedDict, total=False):
    """LangGraph 状态（对应 stage-3 第 4B 轮约定：query / chatType / 检索结果 /
    生成结果 / citations / 耗时）。"""

    query: str
    chat_type: str
    # 各链路可选入参（来自统一请求体）
    period: str
    focus: str | None
    tags: list[str] | None
    log_type: str | None
    start_time: int | None
    end_time: int | None
    # 检索中间产物（本轮回落到 citations；第 6 轮可观测补全召回条数/耗时）
    docs: list[dict]
    # 输出
    content: str                          # 生成结果主文本
    citations: list[dict]                 # 引用溯源（检索类链路）
    meta: dict[str, Any]                  # 附加元信息
    related_errors: list[dict]            # 历史同类报错（代码分析）
    timings: Annotated[dict[str, float], _merge_timings]   # 各节点耗时（秒）


@dataclass
class ChatOutcome:
    """非流式统一编排的输出（归一化 5 条链路结果）。"""

    chat_type: str
    content: str = ""
    citations: list[dict] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    related_errors: list[dict] = field(default_factory=list)


@dataclass
class StreamOutcome:
    """流式统一编排的输出（前置事件 + token 增量迭代器）。

    ``preamble`` 为有序 dict，按需含 ``meta`` / ``related_errors`` / ``citations``，
    由上层 SSE 在首个 delta 前依次下发。
    """

    chat_type: str
    preamble: dict
    tokens: object


# ---------------------------------------------------------------------------
# 图节点
# ---------------------------------------------------------------------------
def _classify(state: GraphState) -> dict:
    """分类节点：已显式指定 chatType 时跳过；否则 LLM 分类意图。"""
    if state.get("chat_type"):
        return {}
    t0 = time.perf_counter()
    chat_type = classify_intent(state["query"])
    return {"chat_type": chat_type, "timings": {"classify": round(time.perf_counter() - t0, 4)}}


def _knowledge_qa_node(state: GraphState) -> dict:
    t0 = time.perf_counter()
    result = knowledge_qa.answer(
        state["query"],
        tags=state.get("tags"),
        log_type=state.get("log_type"),
        start_time=state.get("start_time"),
        end_time=state.get("end_time"),
    )
    return {
        "content": result.answer,
        "citations": result.citations,
        "timings": {"knowledge_qa": round(time.perf_counter() - t0, 4)},
    }


def _summary_node(state: GraphState) -> dict:
    t0 = time.perf_counter()
    result = summary.summarize(
        state.get("period", "week"),
        tags=state.get("tags"),
        log_type=state.get("log_type"),
        start_time=state.get("start_time"),
        end_time=state.get("end_time"),
        focus=state.get("focus"),
    )
    return {
        "content": result.summary,
        "citations": result.citations,
        "meta": {
            "period": result.period,
            "start_time": result.start_time,
            "end_time": result.end_time,
            "focus": result.focus,
        },
        "timings": {"summary": round(time.perf_counter() - t0, 4)},
    }


def _log_generate_node(state: GraphState) -> dict:
    t0 = time.perf_counter()
    content = log_generate.generate(state["query"])
    return {"content": content, "timings": {"log_generate": round(time.perf_counter() - t0, 4)}}


def _code_analysis_node(state: GraphState) -> dict:
    t0 = time.perf_counter()
    result = code_analysis.analyze(state["query"])
    return {
        "content": result.content,
        "meta": {
            "error_type": result.error_type,
            "fingerprint": result.fingerprint,
            "root_cause": result.root_cause,
            "solution": result.solution,
        },
        "related_errors": result.related_errors,
        "timings": {"code_analysis": round(time.perf_counter() - t0, 4)},
    }


def _api_doc_node(state: GraphState) -> dict:
    t0 = time.perf_counter()
    content = api_doc.generate(state["query"])
    return {"content": content, "timings": {"api_doc": round(time.perf_counter() - t0, 4)}}


_CHAIN_NODES = ("knowledge_qa", "summary", "log_generate", "code_analysis", "api_doc")


def _route(state: GraphState) -> str:
    """条件边分流函数：返回下一个节点名（与 5 个链路节点同名，即 chatType 值）。"""
    chat_type = state["chat_type"]
    if chat_type not in _CHAIN_NODES:
        # 防御性：正常经 ChatRequest 枚举校验 + classify 兜底不会走到这里；
        # 直接调用 run_chat/build_state 传入非法值时给出明确报错，而非 langgraph 内部错。
        raise ValueError(f"未知 chatType: {chat_type}")
    return chat_type


def build_graph():
    """构建并编译 LangGraph 状态图（classify -> route -> 5 链路节点 -> end）。"""
    g = StateGraph(GraphState)
    g.add_node("classify", _classify)
    g.add_node("knowledge_qa", _knowledge_qa_node)
    g.add_node("summary", _summary_node)
    g.add_node("log_generate", _log_generate_node)
    g.add_node("code_analysis", _code_analysis_node)
    g.add_node("api_doc", _api_doc_node)

    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", _route)
    for node in _CHAIN_NODES:
        g.add_edge(node, END)
    return g.compile()


_GRAPH = None


def get_graph():
    """返回缓存的编译后状态图（惰性构建，避免每次请求重复 compile）。"""
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------
def build_state(
    chat_type: ChatType | str | None,
    query: str,
    period: str = "week",
    focus: str | None = None,
    tags: list[str] | None = None,
    log_type: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
) -> dict:
    """把统一请求体归一化为 LangGraph 初始 state（chatType 枚举 -> 字符串值）。"""
    ct = chat_type.value if isinstance(chat_type, ChatType) else (chat_type or "")
    return {
        "query": query or "",
        "chat_type": ct,
        "period": period or "week",
        "focus": focus,
        "tags": tags,
        "log_type": log_type,
        "start_time": start_time,
        "end_time": end_time,
    }


def run_chat(state: dict) -> ChatOutcome:
    """非流式：跑完整 graph.invoke，返回归一化输出。"""
    final = get_graph().invoke(state)
    # 第 6 轮可观测：回填最终命中链路类型（显式指定时 classify 节点会跳过，这里兜底回填）
    tracing.set_chat_type(final["chat_type"])
    return ChatOutcome(
        chat_type=final["chat_type"],
        content=final.get("content", ""),
        citations=final.get("citations", []),
        meta=final.get("meta", {}),
        related_errors=final.get("related_errors", []),
    )


def _resolve_chat_type(state: dict) -> str:
    """确定最终 chatType：显式指定直连，否则走与 classify 节点相同的 LLM 分类。"""
    chat_type = state.get("chat_type") or ""
    if not chat_type:
        chat_type = classify_intent(state["query"])
    return chat_type


def _dispatch_stream(chat_type: str, state: dict) -> StreamOutcome:
    """按 chatType 分派到对应链路的 stream_* 函数，打包前置事件 + token 迭代器。"""
    query = state["query"]
    if chat_type == "knowledge_qa":
        citations, tokens = knowledge_qa.stream_answer(
            query,
            tags=state.get("tags"),
            log_type=state.get("log_type"),
            start_time=state.get("start_time"),
            end_time=state.get("end_time"),
        )
        return StreamOutcome(chat_type, {"citations": citations}, tokens)
    if chat_type == "summary":
        citations, tokens, meta = summary.stream_summary(
            state.get("period", "week"),
            tags=state.get("tags"),
            log_type=state.get("log_type"),
            start_time=state.get("start_time"),
            end_time=state.get("end_time"),
            focus=state.get("focus"),
        )
        return StreamOutcome(chat_type, {"meta": meta, "citations": citations}, tokens)
    if chat_type == "log_generate":
        return StreamOutcome(chat_type, {}, log_generate.stream_generate(query))
    if chat_type == "code_analysis":
        related_errors, meta, tokens = code_analysis.stream_analyze(query)
        return StreamOutcome(chat_type, {"meta": meta, "related_errors": related_errors}, tokens)
    if chat_type == "api_doc":
        return StreamOutcome(chat_type, {}, api_doc.stream_generate(query))
    raise ValueError(f"未知 chatType: {chat_type}")


def stream_chat(state: dict) -> StreamOutcome:
    """流式：确定 chatType 后分派到对应链路流式输出。

    意图分类复用与 graph classify 节点相同的 ``classify_intent``（显式 chatType 直连），
    保证流式与非流式的路由口径一致。
    """
    chat_type = _resolve_chat_type(state)
    tracing.set_chat_type(chat_type)
    return _dispatch_stream(chat_type, state)
