"""复盘总结服务（检索类链路，第 4A 轮）。

链路：按时间范围检索（复用 HybridRetriever，关闭重排、放宽 top_k 以追求覆盖）->
拼接周 / 月复盘 Prompt -> LLM 汇总（技术成长 / 问题汇总 / 改进建议）。

支持可选 ``focus``（复盘关注点）：传入时作为检索 query 并写入 Prompt，否则回退配置的通用查询词。

纯业务函数 + 框架无关，供 4B 轮 LangGraph 节点复用。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt
from app.services._base import format_context, to_citations
from app.utils import cache as result_cache
from app.utils import fallback


@dataclass
class SummaryResult:
    """复盘总结返回结构。"""

    summary: str
    period: str
    start_time: int
    end_time: int
    focus: str | None = None
    citations: list[dict] = field(default_factory=list)


def resolve_time_range(
    period: str,
    start_time: int | None = None,
    end_time: int | None = None,
) -> tuple[int, int]:
    """解析复盘时间范围（epoch 秒）。

    - start_time / end_time 都未传：按 period 取默认区间（week=近 7 天，month=近 30 天）。
    - 只传其一：另一侧取默认（起点取 0，终点取当前时间）。
    - 解析后若 start > end，抛 ValueError（倒置区间 / 起始时间在未来）。
    """
    if start_time is None and end_time is None:
        now = int(time.time())
        days = 7 if period == "week" else 30
        return now - days * 86400, now
    now = int(time.time())
    start = start_time if start_time is not None else 0
    end = end_time if end_time is not None else now
    if start > end:
        raise ValueError(f"起始时间(start_time={start})不能晚于结束时间(end_time={end})")
    return start, end


def _format_time_range(start_time: int, end_time: int) -> str:
    fmt = "%Y-%m-%d"
    return f"{datetime.fromtimestamp(start_time).strftime(fmt)} ~ {datetime.fromtimestamp(end_time).strftime(fmt)}"


def _retrieve(
    period: str,
    tags: list[str] | None,
    log_type: str | None,
    start_time: int | None,
    end_time: int | None,
    focus: str | None,
    user_id: int | None,
) -> tuple[int, int, list[dict]]:
    """复盘检索：按时间范围召回，关闭重排、放宽 top_k 追求覆盖面。

    检索 query 优先取 focus（用户关注点），缺省回退配置的 summary_query。
    """
    cfg = get_settings().retrieval
    start, end = resolve_time_range(period, start_time, end_time)
    query = focus or cfg.summary_query
    # 检索依赖（torch / chromadb / 模型）较重，延迟导入：让 services / app 启动不拉起重依赖
    from app.retrieval.retriever import get_retriever

    docs = get_retriever().retrieve(
        query,
        tags=tags,
        log_type=log_type,
        start_time=start,
        end_time=end,
        user_id=user_id,
        enable_rerank=False,
        top_k=cfg.summary_top_k,
    )
    return start, end, docs


def build_messages(
    period: str,
    start_time: int,
    end_time: int,
    docs: list[dict],
    focus: str | None = None,
) -> list[dict]:
    """构造复盘 messages（system 模板注入周期，user 模板注入时间范围 / 关注点 / 片段）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.summary_system, period="周" if period == "week" else "月")
    focus_line = f"【复盘关注点】{focus}" if focus else ""
    user = render_prompt(
        prompts.summary_user,
        time_range=_format_time_range(start_time, end_time),
        focus_line=focus_line,
        context=format_context(docs),
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _key(
    period: str,
    tags: list[str] | None,
    log_type: str | None,
    start_time: int | None,
    end_time: int | None,
    focus: str | None,
    user_id: int | None,
) -> str:
    """构造缓存 key：用户 / 周期 / 关注点 / 检索过滤 + 配置指纹。

    user_id 必须纳入 key：否则不同用户相同复盘条件会命中同一缓存，跨用户数据串味。

    注意：start_time / end_time 为 None 时（按 period 推算「近 N 天」），key 中该字段为 null，
    两个未显式传时间的「周复盘」请求因此得到相同 key、命中同一缓存，TTL 内返回同一时间窗口的结果——
    这是结果缓存的预期取舍：用「窗口冻结」换取跳过检索 + LLM 的开销。
    """
    return result_cache.build_key("summary", {
        "period": period,
        "focus": focus,
        "tags": sorted(tags) if tags else [],
        "log_type": log_type,
        "start_time": start_time,
        "end_time": end_time,
        "user_id": user_id,
    })


def summarize(
    period: str = "week",
    *,
    tags: list[str] | None = None,
    log_type: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    focus: str | None = None,
    user_id: int | None = None,
) -> SummaryResult:
    """非流式复盘总结，返回 summary + 时间范围 + citations。

    结果走 Redis 缓存；LLM 超时 / 报错时降级返回检索到的日志片段（不抛 500）。
    """
    cache = result_cache.get_result_cache()
    key = _key(period, tags, log_type, start_time, end_time, focus, user_id)

    def compute() -> SummaryResult:
        start, end, docs = _retrieve(period, tags, log_type, start_time, end_time, focus, user_id)
        text = fallback.call_llm("summary", build_messages(period, start, end, docs, focus), retrieval_docs=docs)
        return SummaryResult(
            summary=text,
            period=period,
            start_time=start,
            end_time=end,
            focus=focus,
            citations=to_citations(docs),
        )

    return result_cache.cached_or_compute(cache, key, compute, lambda d: SummaryResult(**d))


def stream_summary(
    period: str = "week",
    *,
    tags: list[str] | None = None,
    log_type: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    focus: str | None = None,
    user_id: int | None = None,
) -> tuple[list[dict], object, dict]:
    """流式复盘：返回 ``(citations, token 迭代器, meta)``。

    meta 携带最终生效的时间范围与关注点（period / start_time / end_time / focus），
    供上层在流式开始前下发，弥补流式下无法从 JSON 响应读取时间范围的缺口。
    token 迭代器套流式降级：流中断补提示，不抛 error。
    """
    start, end, docs = _retrieve(period, tags, log_type, start_time, end_time, focus, user_id)
    citations = to_citations(docs)
    tokens = fallback.stream_with_fallback(
        "summary", get_llm_client().stream_chat(build_messages(period, start, end, docs, focus))
    )
    meta = {"period": period, "start_time": start, "end_time": end, "focus": focus}
    return citations, tokens, meta
