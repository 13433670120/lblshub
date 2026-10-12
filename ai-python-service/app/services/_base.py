"""services 层共享工具（第 4A 轮）。

提供「检索结果 -> 引用溯源（citations）/ 编号上下文」的转换，供检索类链路
（knowledge_qa / summary）复用，避免重复实现。
"""
from __future__ import annotations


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
