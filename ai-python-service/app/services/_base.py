"""services 层共享工具（第 4A 轮）。

提供「检索结果 -> 引用溯源（citations）/ 编号上下文」的转换，供检索类链路
（knowledge_qa / summary）复用，避免重复实现。
"""
from __future__ import annotations

import re

# 异常类名正则：匹配以 Exception/Error 结尾的大写开头类名（如 NullPointerException / TimeoutException）
_EXCEPTION_RE = re.compile(r"\b([A-Z][A-Za-z0-9_$]*(?:Exception|Error))\b")


def to_citation(doc: dict) -> dict:
    """把检索返回的文档 dict 转为引用溯源结构（供响应模型序列化）。"""
    return {
        "id": doc.get("id"),
        "content": doc.get("document"),
        "score": doc.get("score"),
        "source": doc.get("source"),
        "metadata": doc.get("metadata") or {},
    }


def to_citations(docs: list[dict]) -> list[dict]:
    """把检索结果列表批量转为引用溯源列表。"""
    return [to_citation(d) for d in docs]


def format_context(docs: list[dict]) -> str:
    """把检索文档拼成带 ``[n]`` 编号的上下文，供 LLM 引用溯源。

    每个文档一段：``[1] 内容``；编号与模型回答中的引用标记一致，
    让用户能通过 [n] 定位到 citations 里的对应来源。
    """
    if not docs:
        return "（无检索结果）"
    return "\n".join(f"[{i}] {doc.get('document') or ''}" for i, doc in enumerate(docs, start=1))


def extract_exception_type(code: str) -> str:
    """从报错文本正则提取异常类名（如 java.lang.NullPointerException -> NullPointerException）。

    异常类名通常明明白白写在堆栈第一行，正则确定性提取比 LLM 更稳、零成本，
    作为 code-analysis 的 error_type 归并键来源。提取失败返回空字符串，由 LLM 兜底。
    """
    m = _EXCEPTION_RE.search(code or "")
    return m.group(1) if m else ""
