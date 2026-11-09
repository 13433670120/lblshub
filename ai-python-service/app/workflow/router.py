"""意图路由（第 4B 轮）。

用 LLM 把用户输入分类为 5 类意图之一（knowledge_qa / summary / log_generate /
code_analysis / api_doc），供统一入口 ``/api/ai/chat`` 在未显式指定 chatType 时调用。

- 分类走低温（``settings.router.temperature``，默认 0.0），追求稳定。
- LLM 输出做别名归一化（英文 / 中文 / 近义说法统一到 5 类枚举值）。
- 解析失败回退 ``settings.router.fallback_type``（默认 knowledge_qa，核心 RAG 链路最安全）。
"""
from __future__ import annotations

from app.config import get_settings
from app.core.prompts import render_prompt
from app.schemas.chat import ChatType
from app.utils import tracing
from app.utils import fallback

# 别名归一化表：LLM 可能输出英文枚举名、中文名或近义说法，统一归一到 5 类枚举值。
# 同一类目内多个别名指向同一 target，因此子串匹配顺序不影响跨类正确性。
_ALIASES: dict[str, str] = {
    # knowledge_qa（知识问答）
    "knowledge_qa": "knowledge_qa",
    "knowledgeqa": "knowledge_qa",
    "knowledge": "knowledge_qa",
    "知识问答": "knowledge_qa",
    "知识库问答": "knowledge_qa",
    "问答": "knowledge_qa",
    "知识": "knowledge_qa",
    # summary（复盘总结）
    "summary": "summary",
    "复盘": "summary",
    "复盘总结": "summary",
    "总结": "summary",
    "周报": "summary",
    "月报": "summary",
    # log_generate（日志生成）
    "log_generate": "log_generate",
    "loggenerate": "log_generate",
    "日志生成": "log_generate",
    "生成日志": "log_generate",
    "写日志": "log_generate",
    "开发日志": "log_generate",
    # code_analysis（代码问题分析）
    "code_analysis": "code_analysis",
    "codeanalysis": "code_analysis",
    "代码分析": "code_analysis",
    "代码问题分析": "code_analysis",
    "报错分析": "code_analysis",
    "代码问题": "code_analysis",
    # api_doc（接口文档生成）
    "api_doc": "api_doc",
    "apidoc": "api_doc",
    "接口文档": "api_doc",
    "接口文档生成": "api_doc",
    "文档生成": "api_doc",
}


def normalize_intent(raw: str | None) -> str | None:
    """把 LLM 原始输出归一化为 5 类枚举值，无法识别返回 None。

    依次尝试：整串精确匹配 -> 首 token 匹配（英文场景）-> 子串命中（兼容
    LLM 输出如「分类：summary」这类带前后缀的情况）。
    """
    text = (raw or "").strip().strip("`\"'。.!！？?：:，,、 ").lower()
    if not text:
        return None
    if text in _ALIASES:
        return _ALIASES[text]
    first = text.split()[0] if text.split() else text
    if first in _ALIASES:
        return _ALIASES[first]
    for alias, target in _ALIASES.items():
        if alias in text:
            return target
    return None


def classify_intent(query: str) -> str:
    """LLM 分类用户输入到 5 类意图之一，解析失败回退兜底链路。"""
    cfg = get_settings()
    messages = [
        {"role": "system", "content": render_prompt(cfg.prompts.intent_classify_system)},
        {"role": "user", "content": render_prompt(cfg.prompts.intent_classify_user, query=query)},
    ]
    # 第 6 轮可观测：记录「查询/意图分类」阶段耗时（含其内部 LLM 调用），并回填命中类型。
    # 注意：classify 与内层 llm 是父子阶段（classify 耗时包含 llm 子耗时），二者存在包含关系；
    # 阶段四若需精确累计各阶段耗时，应以顶层 duration_ms 为准，勿对父子阶段简单相加。
    # 第 7 轮降级：LLM 分类失败时回退到 router.fallback_type（try_llm 不抛异常）。
    with tracing.span("classify"):
        raw, _ = fallback.try_llm(messages, temperature=cfg.router.temperature)
    chat_type = normalize_intent(raw) or cfg.router.fallback_type
    tracing.set_chat_type(chat_type)
    return chat_type


# 启动时校验兜底链路必须是合法枚举值，避免配错导致 LangGraph 路由到不存在的节点。
# 用显式 raise（而非 assert）：assert 在 `python -O` 下会被剥离，配错时静默失效。
_VALID_TYPES = {c.value for c in ChatType}
if get_settings().router.fallback_type not in _VALID_TYPES:
    raise ValueError(
        f"router.fallback_type 配置非法: {get_settings().router.fallback_type!r}，"
        f"必须为 {sorted(_VALID_TYPES)} 之一"
    )
