"""接口文档生成服务（生成类链路，第 4A 轮）。

链路：提示词工程，把粘贴的接口代码 / 描述生成标准化接口文档
（功能说明、请求参数、返回值、调用示例）。不涉及检索。
"""
from __future__ import annotations

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt
from app.utils import cache as result_cache
from app.utils import fallback


def build_messages(code: str) -> list[dict]:
    """构造接口文档 messages（system 模板 + user 模板注入代码/描述）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.api_doc_system)
    user = render_prompt(prompts.api_doc_user, code=code)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def generate(code: str) -> str:
    """非流式生成接口文档，返回完整 Markdown 文本。

    结果走 Redis 缓存（生成类无检索，降级时返回兜底提示）。
    """
    key = result_cache.build_key("api_doc", {"code": code})
    return result_cache.cached_str(
        result_cache.get_result_cache(),
        key,
        lambda: fallback.call_llm("api_doc", build_messages(code)),
    )


def stream_generate(code: str):
    """流式生成：逐段产出接口文档（token 迭代器，套流式降级）。"""
    yield from fallback.stream_with_fallback(
        "api_doc", get_llm_client().stream_chat(build_messages(code))
    )
