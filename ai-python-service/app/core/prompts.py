"""Prompt 模板渲染工具（第 4A 轮）。

Prompt 模板外置到 config.yaml（``settings.prompts.*``），业务代码用 :func:`render_prompt`
注入动态内容（query / context / time_range 等）。占位符用 ``{key}`` 表示。

实现上只做「显式 key 的字符串替换」，而不是用 ``str.format()``：
模板里其余花括号（如 JSON / 代码示例里的 ``{}``）会原样保留，
避免对含代码/JSON 的模板误报 KeyError / 花括号转义问题。
"""
from __future__ import annotations


def render_prompt(template: str, **kwargs) -> str:
    """把模板中的 ``{key}`` 替换为对应值。

    参数：
        template: 含 ``{key}`` 占位符的模板串
        **kwargs: 占位符 -> 实际值 的映射

    返回：
        替换后的字符串。未显式传入的占位符保持原样（便于发现漏传）。
    """
    result = template
    for key, value in kwargs.items():
        result = result.replace("{" + key + "}", str(value))
    return result
