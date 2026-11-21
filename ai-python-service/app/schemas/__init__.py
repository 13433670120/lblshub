"""Pydantic 请求 / 响应模型（第 4A 轮）。

- common：统一返回体 Result[T]
- chat：ChatType 枚举 + 5 类功能请求 / 响应模型
"""
from app.schemas.chat import (
    ApiDocRequest,
    ApiDocResponse,
    ChatType,
    Citation,
    CodeAnalysisRequest,
    CodeAnalysisResponse,
    ErrorArchiveRequest,
    ErrorCase,
    KnowledgeQARequest,
    KnowledgeQAResponse,
    LogGenerateRequest,
    LogGenerateResponse,
    SummaryRequest,
    SummaryResponse,
)
from app.schemas.common import Result
from app.schemas.ingest import IngestResponse, LogIngestRequest, RebuildResponse

__all__ = [
    "Result",
    "ChatType",
    "Citation",
    "ErrorCase",
    "KnowledgeQARequest",
    "KnowledgeQAResponse",
    "SummaryRequest",
    "SummaryResponse",
    "LogGenerateRequest",
    "LogGenerateResponse",
    "CodeAnalysisRequest",
    "CodeAnalysisResponse",
    "ErrorArchiveRequest",
    "ApiDocRequest",
    "ApiDocResponse",
    "LogIngestRequest",
    "IngestResponse",
    "RebuildResponse",
]
