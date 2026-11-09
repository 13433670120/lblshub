"""代码问题分析服务（检索增强链路，第 4A 增强轮）。

链路：检索历史同类报错（ErrorLogStore，带 count 高频统计）-> 拼接 Prompt -> LLM 生成分析
（结合历史经验给出「你以前犯过 N 次」的判断）；同时用 LLM 提取本次报错的
error_type / fingerprint / root_cause / solution，供前端「确认后归档」使用。

纯业务函数 + 框架无关，供后续 LangGraph / 网关复用。
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt
from app.services._base import extract_exception_type
from app.utils import cache as result_cache
from app.utils import fallback


@dataclass
class CodeAnalysisResult:
    """代码分析返回结构（正文 + 提取元信息 + 历史案例）。"""

    content: str
    error_type: str | None = None
    fingerprint: str | None = None
    root_cause: str | None = None
    solution: str | None = None
    related_errors: list[dict] = field(default_factory=list)


def _retrieve_history(code: str) -> list[dict]:
    """检索历史同类报错（enable_history=false 时返回空，退化为纯 LLM）。

    报错库依赖（chromadb / 模型）较重，延迟导入，让 services / app 启动不拉起重依赖。
    """
    cfg = get_settings().error_log
    if not cfg.enable_history:
        return []
    from app.retrieval.error_store import get_error_log_store

    return get_error_log_store().search(code, top_k=cfg.top_k)


def _format_error_context(errors: list[dict]) -> str:
    """把历史案例拼成带「次数/根因/方案」的上下文。"""
    if not errors:
        return "（暂无历史报错记录）"
    lines: list[str] = []
    for i, e in enumerate(errors, start=1):
        meta = e.get("metadata") or {}
        lines.append(
            f"[{i}] 异常类型={meta.get('error_type')} 出现次数={meta.get('count', 1)}\n"
            f"    根因：{meta.get('root_cause') or '（无）'}\n"
            f"    解决方案：{meta.get('solution') or '（无）'}"
        )
    return "\n".join(lines)


def _to_error_cases(errors: list[dict]) -> list[dict]:
    """把检索原始结果清洗成前端可直接展示的案例结构。"""
    cases: list[dict] = []
    for e in errors:
        meta = e.get("metadata") or {}
        cases.append({
            "error_type": meta.get("error_type"),
            "fingerprint": meta.get("fingerprint"),
            "count": meta.get("count", 1),
            "root_cause": meta.get("root_cause"),
            "solution": meta.get("solution"),
            "score": e.get("score"),
        })
    return cases


def build_messages(code: str, history: list[dict]) -> list[dict]:
    """构造代码分析 messages（system 模板 + user 模板注入历史 context / 本次报错）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.code_analysis_system)
    user = render_prompt(prompts.code_analysis_user, context=_format_error_context(history), code=code)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _parse_json(text: str) -> dict:
    """容错解析 LLM 返回的 JSON（剥离 ```json 代码块 / 贪婪取首个 {..} 整段，兼容嵌套）。"""
    text = (text or "").strip()
    # 去掉代码块围栏（```json / ```），再取第一个 { 到最后一个 } 的整段
    text = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or start >= end:
        return {}
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        return {}


def extract_error_info(code: str) -> dict:
    """提取本次报错元信息。

    error_type（归并键）优先用正则确定性提取，LLM 只作兜底（措辞不漂移）；
    root_cause / solution / fingerprint 仍需 LLM 语义理解生成，fingerprint 仅作展示描述。
    """
    error_type = extract_exception_type(code)

    prompts = get_settings().prompts
    messages = [
        {"role": "system", "content": render_prompt(prompts.error_extract_system)},
        {"role": "user", "content": render_prompt(prompts.error_extract_user, code=code)},
    ]
    # 提取用低温度，结果更稳定；LLM 失败时降级：只用正则提取的 error_type，
    # root_cause / solution 置空（不因 LLM 抖动导致整请求 500）
    raw, _ = fallback.try_llm(messages, temperature=0.0)
    data = _parse_json(raw or "")

    error_type = error_type or (data.get("error_type") or "").strip() or "未知错误"
    return {
        "error_type": error_type,
        "fingerprint": (data.get("fingerprint") or "").strip() or error_type,
        "root_cause": (data.get("root_cause") or "").strip(),
        "solution": (data.get("solution") or "").strip(),
    }

# CodeAnalysisResult是由两次请求LLM的答案组成，会不会存在两次请求llm给的回答有冲突的情况呢
# 1.温度不同（关键）
# 调用 ① chat(build_messages(...)) 用默认温度 0.7（正文要流畅自然）。
# 调用 ② chat(messages, temperature=0.0) 显式低温（code_analysis.py:115），结构化 JSON 要稳定
# 2.即使措辞不一致，也不会污染数据
# 真正的冲突风险点在 root_cause / solution：它们同时出现在正文（content 里的「报错原因/修复方案」）和结构化 meta（root_cause/solution）里，两次调用可能给出不同措辞。
# 但关键在：meta 只有在用户确认后才归档（error_archive 流程），且归档时 error_type 归并键走正则优先（code_analysis.py:107、code_analysis.py:118），不依赖 LLM 措辞，所以同类报错仍能稳定合并
def analyze(code: str) -> CodeAnalysisResult:
    """非流式代码分析：检索历史 + LLM 生成 + 提取元信息。

    结果走 Redis 缓存（第 7 轮）：相同报错文本命中缓存直接返回，跳过检索 + 两次 LLM 调用；
    LLM 超时 / 报错时降级返回兜底提示，related_errors 仍单独携带（不抛 500）。
    """
    cache = result_cache.get_result_cache()
    key = result_cache.build_key("code_analysis", {"code": code})

    def compute() -> CodeAnalysisResult:
        history = _retrieve_history(code)
        text = fallback.call_llm("code_analysis", build_messages(code, history))
        meta = extract_error_info(code)
        return CodeAnalysisResult(
            content=text,
            error_type=meta["error_type"],
            fingerprint=meta["fingerprint"],
            root_cause=meta["root_cause"],
            solution=meta["solution"],
            related_errors=_to_error_cases(history),
        )

    return result_cache.cached_or_compute(cache, key, compute, lambda d: CodeAnalysisResult(**d))


def stream_analyze(code: str) -> tuple[list[dict], dict, Iterator[str]]:
    """流式代码分析：返回 ``(related_errors, meta, token 迭代器)``。

    检索与元信息提取同步完成（related_errors / meta 立即可得），
    LLM 分析由 token 迭代器逐段产出，供上层 SSE 依次推送。token 迭代器套流式降级。
    """
    history = _retrieve_history(code)
    meta = extract_error_info(code)
    tokens = fallback.stream_with_fallback(
        "code_analysis", get_llm_client().stream_chat(build_messages(code, history))
    )
    return _to_error_cases(history), meta, tokens
