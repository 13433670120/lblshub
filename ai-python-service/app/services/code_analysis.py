"""代码问题分析服务（生成类链路，第 4A 轮）。

链路：提示词工程，分析粘贴的报错 / 异常堆栈 / 问题代码，
输出报错原因、问题定位、修复方案、规避建议。不涉及检索。
"""
from __future__ import annotations

from app.config import get_settings
from app.core.llm import get_llm_client
from app.core.prompts import render_prompt


def build_messages(code: str) -> list[dict]:
    """构造代码分析 messages（system 模板 + user 模板注入代码/报错）。"""
    prompts = get_settings().prompts
    system = render_prompt(prompts.code_analysis_system)
    user = render_prompt(prompts.code_analysis_user, code=code)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def generate(code: str) -> str:
    """非流式分析，返回完整分析文本。"""
    return get_llm_client().chat(build_messages(code))


def stream_generate(code: str):
    """流式分析：逐段产出分析文本（token 迭代器）。"""
    yield from get_llm_client().stream_chat(build_messages(code))
