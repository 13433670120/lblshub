"""统一返回体 Result[T]（第 4A 轮）。

所有非流式接口统一返回 ``{code, message, data}``，与 Java 后端 Result 约定对齐：
code 与 HTTP 状态语义一致（200 成功 / 400 参数错误 / 500 服务器内部错误）。
"""
from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Result(BaseModel, Generic[T]):
    """统一响应结构。

    - ``code``：业务状态码（与 HTTP 状态语义对齐）
    - ``message``：提示信息
    - ``data``：业务数据（失败时为 None）
    """

    code: int = 200
    message: str = "操作成功"
    data: T | None = None

    @classmethod
    def ok(cls, data: T | None = None, message: str = "操作成功") -> "Result[T]":
        return cls(code=200, message=message, data=data)

    @classmethod
    def fail(cls, code: int = 500, message: str = "服务器内部错误") -> "Result[None]":
        return cls(code=code, message=message, data=None)
