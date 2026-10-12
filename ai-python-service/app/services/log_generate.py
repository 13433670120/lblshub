"""智能日志生成服务（生成类链路，第 4A 轮）。

链路：提示词工程，把简短工作描述扩写成规范化结构化开发日志
（工作内容 / 技术点 / 问题总结 / 后续计划）。不涉及检索。
"""
from __future__ import annotations

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt


def build_messages(description: str) -> list[dict]:
    """构造日志生成 messages（system 模板 + user 模板注入描述）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.log_generate_system)
    user = render_prompt(prompts.log_generate_user, description=description)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def generate(description: str) -> str:
    """非流式生成结构化日志，返回完整文本。"""
    return get_llm_client().chat(build_messages(description))


def stream_generate(description: str):
    """流式生成：逐段产出日志文本（token 迭代器）。"""
    yield from get_llm_client().stream_chat(build_messages(description))
