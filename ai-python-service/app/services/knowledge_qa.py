"""知识库问答服务（检索类链路，第 4A 轮）。

链路：HybridRetriever 检索 -> 拼接带引用的 Prompt -> LLM 生成答案（带 [n] 引用溯源）。

纯业务函数 + 框架无关（只依赖 LLMClient / HybridRetriever 单例），
供 4B 轮 LangGraph 节点复用；不做任何 FastAPI / SSE 相关的事。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt
from app.services._base import format_context, to_citations
from app.utils import cache as result_cache
from app.utils import fallback


@dataclass
class KnowledgeQAResult:
    """知识问答返回结构（answer 文本 + 引用溯源）。"""

    answer: str
    citations: list[dict] = field(default_factory=list)


def retrieve_docs(
    query: str,
    *,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    user_id: int | None = None,
) -> list[dict]:
    """检索相关文档（复用第 3 轮混合检索链路，检索对象为文档库 knowledge_doc）。

    检索依赖（torch / chromadb / 模型）较重，这里延迟导入，
    让 services 模块与 app 启动不拉起重依赖，首次真正检索时才加载。
    """
    from app.retrieval.retriever import get_doc_retriever

    return get_doc_retriever().retrieve(
        query,
        category=category,
        start_time=start_time,
        end_time=end_time,
        user_id=user_id,
    )


def build_messages(query: str, docs: list[dict]) -> list[dict]:
    """构造问答 messages（system 模板 + user 模板注入 context / query）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.knowledge_qa_system)
    user = render_prompt(
        prompts.knowledge_qa_user,
        context=format_context(docs),
        query=query,
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _key(query: str, category: str | None, start_time: int | None, end_time: int | None, user_id: int | None) -> str:
    """构造缓存 key：用户 + 问题 + 检索过滤（category）+ 配置指纹（见 cache.build_key）。

    user_id 必须纳入 key：否则不同用户相同问题会命中同一缓存，造成跨用户数据串味。
    """
    return result_cache.build_key("knowledge_qa", {
        "query": query,
        "category": category,
        "start_time": start_time,
        "end_time": end_time,
        "user_id": user_id,
    })


def answer(
    query: str,
    *,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    user_id: int | None = None,
) -> KnowledgeQAResult:
    """非流式问答，返回 answer + citations。

    结果走 Redis 缓存（第 7 轮）：相同用户 + 相同问题 + 相同过滤条件命中缓存直接返回，跳过检索 + LLM；
    LLM 超时 / 报错时降级返回检索结果（不抛 500）。
    """
    cache = result_cache.get_result_cache()
    key = _key(query, category, start_time, end_time, user_id)

    def compute() -> KnowledgeQAResult:
        docs = retrieve_docs(query, category=category, start_time=start_time, end_time=end_time, user_id=user_id)
        text = fallback.call_llm("knowledge_qa", build_messages(query, docs), retrieval_docs=docs)
        return KnowledgeQAResult(answer=text, citations=to_citations(docs))

    return result_cache.cached_or_compute(cache, key, compute, lambda d: KnowledgeQAResult(**d))


def stream_answer(
    query: str,
    *,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    user_id: int | None = None,
) -> tuple[list[dict], object]:
    """流式问答：返回 ``(citations, token 迭代器)``。

    检索同步完成（citations 立即可得），LLM 回答由 token 迭代器逐段产出，
    供上层 SSE 依次推送 citations 事件与 delta 事件。token 迭代器套了流式降级：
    流中断时补一条提示，而非让 SSE 抛 error。
    """
    docs = retrieve_docs(query, category=category, start_time=start_time, end_time=end_time, user_id=user_id)
    citations = to_citations(docs)
    tokens = fallback.stream_with_fallback(
        "knowledge_qa", get_llm_client().stream_chat(build_messages(query, docs))
    )
    return citations, tokens
