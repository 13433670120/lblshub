"""5 类功能链路的请求 / 响应模型 + ChatType 枚举（第 4A 轮）。

- ``ChatType``：5 条链路类型枚举，4B 轮统一入口 ``/api/ai/chat`` 用它做显式路由。
- 请求模型：带 Pydantic 校验（min_length / 类型 / 可选过滤条件 / 空白串 strip / 时间区间）。
- 响应模型：检索类（问答 / 复盘）带 ``citations`` 引用溯源；生成类返回 ``content`` 文本。
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator


class ChatType(str, Enum):
    """5 条功能链路类型。"""

    knowledge_qa = "knowledge_qa"      # 知识库问答（检索类）
    summary = "summary"                # 复盘总结（检索类）
    log_generate = "log_generate"      # 智能日志生成（生成类）
    code_analysis = "code_analysis"    # 代码问题分析（生成类）
    api_doc = "api_doc"                # 接口文档生成（生成类）


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------
class KnowledgeQARequest(BaseModel):
    """知识问答请求（检索对象为文档库 knowledge_doc）。"""

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] = Field(..., description="用户问题")
    user_id: int = Field(..., description="用户 id（向量库 userId 隔离维度）")
    category: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="文档分类过滤（可选）")
    start_time: int | None = Field(default=None, description="起始时间戳（秒，可选）")
    end_time: int | None = Field(default=None, description="结束时间戳（秒，可选）")

    @model_validator(mode="after")
    def check_time_range(self) -> "KnowledgeQARequest":
        if self.start_time is not None and self.end_time is not None and self.start_time > self.end_time:
            raise ValueError("start_time 不能大于 end_time")
        return self


class SummaryRequest(BaseModel):
    """复盘总结请求。"""

    period: Literal["week", "month"] = Field(default="week", description="复盘周期：周/月")
    user_id: int = Field(..., description="用户 id（向量库 userId 隔离维度）")
    focus: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="复盘关注点（可选，缺省用通用查询词）")
    start_time: int | None = Field(default=None, description="起始时间戳（秒，可选，缺省按 period 推算）")
    end_time: int | None = Field(default=None, description="结束时间戳（秒，可选，缺省按 period 推算）")
    tags: list[str] | None = Field(default=None, description="标签过滤（可选）")
    log_type: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="分类过滤（可选）")

    @model_validator(mode="after")
    def check_time_range(self) -> "SummaryRequest":
        if self.start_time is not None and self.end_time is not None and self.start_time > self.end_time:
            raise ValueError("start_time 不能大于 end_time")
        return self


class LogGenerateRequest(BaseModel):
    """智能日志生成请求。"""

    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] = Field(..., description="简短工作描述")


class CodeAnalysisRequest(BaseModel):
    """代码问题分析请求。"""

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)] = Field(..., description="报错信息 / 异常堆栈 / 问题代码")


class ErrorArchiveRequest(BaseModel):
    """报错归档请求（分析确认后提交，复用分析阶段提取的元信息，不额外调 LLM）。"""

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)] = Field(..., description="原始报错文本")
    error_type: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="异常类型")
    fingerprint: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="错误指纹")
    root_cause: str | None = Field(default=None, description="根因")
    solution: str | None = Field(default=None, description="解决方案")


class ApiDocRequest(BaseModel):
    """接口文档生成请求。"""

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)] = Field(..., description="接口代码或描述文本")


class ChatRequest(BaseModel):
    """统一入口请求（第 4B 轮，POST /api/ai/chat）。

    - ``chat_type``：显式指定则直连对应链路；None 走 LLM 意图分类。
    - ``query``：统一主输入（问答问题 / 工作描述 / 报错文本 / 接口代码）。
    - 其余字段为某几条链路专用的可选结构参数，其余链路忽略。
    """

    chat_type: ChatType | None = Field(default=None, description="显式指定链路类型；None 走意图分类")
    user_id: int = Field(..., description="用户 id（向量库 userId 隔离维度；生成类链路不使用但仍需携带）")
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20000)] = Field(default="", description="用户输入（问题/工作描述/报错/接口代码，统一上限 20000）")
    period: Literal["week", "month"] = Field(default="week", description="复盘周期（summary 使用）")
    focus: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="复盘关注点（summary 使用）")
    tags: list[str] | None = Field(default=None, description="标签过滤（summary 使用）")
    log_type: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="日志分类过滤（summary 使用）")
    category: Annotated[str | None, StringConstraints(strip_whitespace=True)] = Field(default=None, description="文档分类过滤（knowledge_qa 使用）")
    start_time: int | None = Field(default=None, description="起始时间戳（秒，检索类使用）")
    end_time: int | None = Field(default=None, description="结束时间戳（秒，检索类使用）")

    @model_validator(mode="after")
    def check_query(self) -> "ChatRequest":
        # summary 可只靠 focus / 默认查询词；其余链路都需要 query 作为主输入
        if self.chat_type != ChatType.summary and not self.query:
            raise ValueError("query 不能为空（summary 除外）")
        # 复用 4A 各链路独立的长度上限（统一入口 query 收编了 description/code 等字段）
        if self.chat_type in (ChatType.knowledge_qa, ChatType.log_generate) and len(self.query) > 2000:
            raise ValueError("knowledge_qa / log_generate 链路的 query 长度不能超过 2000")
        if self.start_time is not None and self.end_time is not None and self.start_time > self.end_time:
            raise ValueError("start_time 不能大于 end_time")
        return self


# ---------------------------------------------------------------------------
# 响应模型
# ---------------------------------------------------------------------------
class Citation(BaseModel):
    """单条引用溯源（检索命中的知识库片段）。"""

    id: str | None = None
    content: str | None = None
    score: float | None = None
    source: str | None = None          # 召回来源：vector / bm25 / vector+bm25
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeQAResponse(BaseModel):
    """知识问答响应（answer + 引用溯源）。"""

    answer: str
    citations: list[Citation] = Field(default_factory=list)


class SummaryResponse(BaseModel):
    """复盘总结响应（summary + 时间范围 + 关注点 + 引用溯源）。"""

    summary: str
    period: str
    start_time: int | None = None
    end_time: int | None = None
    focus: str | None = None
    citations: list[Citation] = Field(default_factory=list)


class LogGenerateResponse(BaseModel):
    """智能日志生成响应。"""

    content: str


class ErrorCase(BaseModel):
    """一条历史报错案例（检索命中，带高频次数）。"""

    error_type: str | None = None
    fingerprint: str | None = None
    count: int = 1
    root_cause: str | None = None
    solution: str | None = None
    score: float | None = None


class CodeAnalysisResponse(BaseModel):
    """代码问题分析响应（正文 + 提取元信息 + 历史案例）。"""

    content: str
    error_type: str | None = None
    fingerprint: str | None = None
    root_cause: str | None = None
    solution: str | None = None
    related_errors: list[ErrorCase] = Field(default_factory=list)


class ApiDocResponse(BaseModel):
    """接口文档生成响应。"""

    content: str


class ChatResponse(BaseModel):
    """统一入口响应（第 4B 轮）：把 5 条链路输出归一化为统一结构。

    - ``content``：主文本（问答答案 / 复盘总结 / 日志 / 分析 / 文档）
    - ``citations``：引用溯源（仅检索类非空）
    - ``meta``：附加元信息（复盘=时间范围 / 代码分析=error_type 等）
    - ``related_errors``：历史同类报错（仅代码分析非空）
    """

    chat_type: str
    content: str = ""
    citations: list[Citation] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    related_errors: list[ErrorCase] = Field(default_factory=list)
