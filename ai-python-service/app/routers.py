"""AI 功能 REST 接口（第 4A 轮）。

对外暴露 5 条功能链路的非流式 + SSE 流式接口，供阶段四 Java WebClient 调用。

- 非流式接口：统一返回体 ``Result[T]``（code / message / data）+ Pydantic 入参校验。
- 流式接口：``sse-starlette`` 的 ``EventSourceResponse``，逐 token 推送。

SSE 流式事件约定（客户端据此解析）：

    + event=meta            data={...}（复盘=时间范围；代码分析=提取的 error_type/fingerprint/...）
    + event=related_errors  data=[历史报错案例]（仅代码分析，含 count 高频次数）
    + event=citations       data=[引用溯源]   （仅检索类：问答 / 复盘；在首个 delta 前发送）
    + event=delta           data={"content": 增量文本}
    + event=trace           data={traceInfo 完整 JSON}（第 6 轮：各阶段耗时/召回条数/token 用量，done 前发送）
    + event=done            data={"status":"ok"}
    + event=error           data={"message": 错误信息}
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sse_starlette.sse import EventSourceResponse

from app.schemas.chat import (
    ApiDocRequest,
    ApiDocResponse,
    ChatRequest,
    ChatResponse,
    CodeAnalysisRequest,
    CodeAnalysisResponse,
    ErrorArchiveRequest,
    KnowledgeQARequest,
    KnowledgeQAResponse,
    LogGenerateRequest,
    LogGenerateResponse,
    SummaryRequest,
    SummaryResponse,
)
from app.schemas.common import Result
from app.schemas.ingest import FileIngestRequest, IngestResponse, LogIngestRequest, RebuildResponse
from app.services import api_doc, code_analysis, error_archive, ingest, knowledge_qa, log_generate, summary
from app.utils import tracing
from app.workflow import graph as chat_graph

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["AI"])


def _sse(event: str, data) -> dict:
    """构造一条 SSE 事件（data 自动 JSON 序列化，供 EventSourceResponse 使用）。"""
    return {"event": event, "data": json.dumps(data, ensure_ascii=False)}


def _finish_stream() -> Iterator[dict]:
    """流式正常收尾：先发 ``trace`` 事件（完整 traceInfo，供阶段四 Java 落库 traceInfo 字段），再发 ``done``。

    放在所有 delta 之后调用——此时 LLM 流已消费完，token 用量已记录，traceInfo 是完整的。
    无 trace 上下文（脚本直接驱动生成器）时跳过 trace 事件，只发 done，保证不报错。
    """
    trace = tracing.get_trace()
    if trace is not None:
        yield _sse("trace", trace.to_dict())
    yield _sse("done", {"status": "ok"})


# ---------------------------------------------------------------------------
# 知识问答（检索类）
# ---------------------------------------------------------------------------
@router.post("/knowledge-qa", response_model=Result[KnowledgeQAResponse])
def knowledge_qa_endpoint(req: KnowledgeQARequest) -> Result[KnowledgeQAResponse]:
    result = knowledge_qa.answer(
        req.query,
        category=req.category,
        start_time=req.start_time,
        end_time=req.end_time,
        user_id=req.user_id,
    )
    return Result.ok(KnowledgeQAResponse(answer=result.answer, citations=result.citations))


@router.post("/knowledge-qa/stream")
def knowledge_qa_stream(req: KnowledgeQARequest) -> EventSourceResponse:
    def gen() -> Iterator[dict]:
        try:
            citations, tokens = knowledge_qa.stream_answer(
                req.query,
                category=req.category,
                start_time=req.start_time,
                end_time=req.end_time,
                user_id=req.user_id,
            )
            yield _sse("citations", citations)
            for token in tokens:
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001 - 流式开始后无法返回 JSON，改用 error 事件
            logger.exception("knowledge-qa 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())


# ---------------------------------------------------------------------------
# 复盘总结（检索类）
# ---------------------------------------------------------------------------
@router.post("/summary", response_model=Result[SummaryResponse])
def summary_endpoint(req: SummaryRequest) -> Result[SummaryResponse]:
    try:
        result = summary.summarize(
            req.period,
            tags=req.tags,
            log_type=req.log_type,
            start_time=req.start_time,
            end_time=req.end_time,
            focus=req.focus,
            user_id=req.user_id,
        )
    except ValueError as exc:
        # 时间区间倒置等参数问题 -> HTTP 400 + 统一 Result（与全局校验 handler 对齐）
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Result.ok(
        SummaryResponse(
            summary=result.summary,
            period=result.period,
            start_time=result.start_time,
            end_time=result.end_time,
            focus=result.focus,
            citations=result.citations,
        )
    )


@router.post("/summary/stream")
def summary_stream(req: SummaryRequest) -> EventSourceResponse:
    def gen() -> Iterator[dict]:
        try:
            citations, tokens, meta = summary.stream_summary(
                req.period,
                tags=req.tags,
                log_type=req.log_type,
                start_time=req.start_time,
                end_time=req.end_time,
                focus=req.focus,
                user_id=req.user_id,
            )
            yield _sse("meta", meta)
            yield _sse("citations", citations)
            for token in tokens:
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001
            logger.exception("summary 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())


# ---------------------------------------------------------------------------
# 智能日志生成（生成类）
# ---------------------------------------------------------------------------
@router.post("/log-generate", response_model=Result[LogGenerateResponse])
def log_generate_endpoint(req: LogGenerateRequest) -> Result[LogGenerateResponse]:
    return Result.ok(LogGenerateResponse(content=log_generate.generate(req.description)))


@router.post("/log-generate/stream")
def log_generate_stream(req: LogGenerateRequest) -> EventSourceResponse:
    def gen() -> Iterator[dict]:
        try:
            for token in log_generate.stream_generate(req.description):
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001
            logger.exception("log-generate 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())


# ---------------------------------------------------------------------------
# 代码问题分析（检索增强）
# ---------------------------------------------------------------------------
@router.post("/code-analysis", response_model=Result[CodeAnalysisResponse])
def code_analysis_endpoint(req: CodeAnalysisRequest) -> Result[CodeAnalysisResponse]:
    result = code_analysis.analyze(req.code)
    return Result.ok(
        CodeAnalysisResponse(
            content=result.content,
            error_type=result.error_type,
            fingerprint=result.fingerprint,
            root_cause=result.root_cause,
            solution=result.solution,
            related_errors=result.related_errors,
        )
    )


@router.post("/code-analysis/stream")
def code_analysis_stream(req: CodeAnalysisRequest) -> EventSourceResponse:
    def gen() -> Iterator[dict]:
        try:
            related_errors, meta, tokens = code_analysis.stream_analyze(req.code)
            yield _sse("meta", meta)
            yield _sse("related_errors", related_errors)
            for token in tokens:
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001
            logger.exception("code-analysis 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())


@router.post("/code-analysis/archive", response_model=Result[dict])
def code_analysis_archive(req: ErrorArchiveRequest) -> Result[dict]:
    # 用户确认分析正确后才归档（分析接口只读不写，保证库内是高质量案例）
    result = error_archive.archive_error(
        req.code, req.error_type, req.fingerprint, req.root_cause, req.solution,
    )
    return Result.ok(result)


@router.get("/code-analysis/stats", response_model=Result[list[dict]])
def code_analysis_stats() -> Result[list[dict]]:
    # 高频错误统计（按异常类型聚合出现次数）
    return Result.ok(error_archive.get_stats())


# ---------------------------------------------------------------------------
# 接口文档生成（生成类）
# ---------------------------------------------------------------------------
@router.post("/api-doc", response_model=Result[ApiDocResponse])
def api_doc_endpoint(req: ApiDocRequest) -> Result[ApiDocResponse]:
    return Result.ok(ApiDocResponse(content=api_doc.generate(req.code)))


@router.post("/api-doc/stream")
def api_doc_stream(req: ApiDocRequest) -> EventSourceResponse:
    def gen() -> Iterator[dict]:
        try:
            for token in api_doc.stream_generate(req.code):
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001
            logger.exception("api-doc 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())


# ---------------------------------------------------------------------------
# 知识库入库 / 删除（阶段四第 2 轮 B / C）：日志入库 + 文档解析入库 + 通用删除
# ---------------------------------------------------------------------------
@router.post("/knowledge/ingest-log", response_model=Result[IngestResponse])
def ingest_log_endpoint(req: LogIngestRequest) -> Result[IngestResponse]:
    chunk_count = ingest.ingest_log(
        req.log_id, req.title, req.content, req.log_type, req.tags, req.timestamp, req.user_id,
    )
    return Result.ok(IngestResponse(chunk_count=chunk_count))


@router.post("/knowledge/ingest-file", response_model=Result[IngestResponse])
def ingest_file_endpoint(req: FileIngestRequest) -> Result[IngestResponse]:
    try:
        chunk_count = ingest.ingest_file(
            req.doc_id, req.file_path, req.file_type, req.category, req.timestamp, req.user_id,
        )
    except ValueError as exc:
        # 文件不存在 / 解析失败 / 无内容 -> HTTP 400 + 统一 Result（不抛 500），
        # Java 据此回写 knowledge_file 的 FAILED + errMsg（待办 #4）
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Result.ok(IngestResponse(chunk_count=chunk_count))


@router.delete("/knowledge/{source_type}/{source_id}", response_model=Result[None])
def delete_knowledge_endpoint(
    source_type: Literal["log", "file"],
    source_id: int,
    user_id: int = Query(..., description="用户 id（向量库 userId 隔离维度）"),
) -> Result[None]:
    ingest.delete_by_source(source_type, source_id, user_id)
    return Result.ok(None)


@router.post("/knowledge/rebuild/{source_type}", response_model=Result[RebuildResponse])
def rebuild_knowledge_endpoint(
    source_type: Literal["log", "file"],
    user_id: int = Query(..., description="用户 id（只清空/重放该用户数据）"),
) -> Result[RebuildResponse]:
    """清空指定知识库并刷新 BM25（重建索引前置步骤，阶段四第 5 轮）。

    真正的全量重放由 Java 逐条调 ``ingest-log`` / ``ingest-file`` 完成，本接口只清空当前用户的分块。
    ``source_type`` ∈ {log, file}：log -> dev_log_knowledge，file -> knowledge_doc。
    """
    deleted = ingest.clear_source_type(source_type, user_id)
    return Result.ok(RebuildResponse(deleted_count=deleted))


# ---------------------------------------------------------------------------
# 统一入口（第 4B 轮）：LangGraph 意图路由
# ---------------------------------------------------------------------------
def _chat_state(req: ChatRequest) -> dict:
    """把统一请求体归一化为 LangGraph 初始 state。"""
    return chat_graph.build_state(
        chat_type=req.chat_type,
        query=req.query,
        period=req.period,
        focus=req.focus,
        tags=req.tags,
        log_type=req.log_type,
        category=req.category,
        start_time=req.start_time,
        end_time=req.end_time,
        user_id=req.user_id,
    )


@router.post("/chat", response_model=Result[ChatResponse])
def chat_endpoint(req: ChatRequest) -> Result[ChatResponse]:
    """统一入口（非流式）：chatType 显式直连对应链路，未指定走 LLM 意图分类。"""
    outcome = chat_graph.run_chat(_chat_state(req))
    return Result.ok(
        ChatResponse(
            chat_type=outcome.chat_type,
            content=outcome.content,
            citations=outcome.citations,
            meta=outcome.meta,
            related_errors=outcome.related_errors,
        )
    )


@router.post("/chat/stream")
def chat_stream(req: ChatRequest) -> EventSourceResponse:
    """统一入口（流式）：经 LangGraph 路由后，按类型分派到对应链路流式输出。"""

    def gen() -> Iterator[dict]:
        try:
            outcome = chat_graph.stream_chat(_chat_state(req))
            # 前置事件顺序与 4A 各流式端点保持一致：meta -> related_errors -> citations
            if "meta" in outcome.preamble:
                yield _sse("meta", outcome.preamble["meta"])
            if "related_errors" in outcome.preamble:
                yield _sse("related_errors", outcome.preamble["related_errors"])
            if "citations" in outcome.preamble:
                yield _sse("citations", outcome.preamble["citations"])
            for token in outcome.tokens:
                yield _sse("delta", {"content": token})
            yield from _finish_stream()
        except Exception as exc:  # noqa: BLE001
            logger.exception("chat 流式失败")
            yield _sse("error", {"message": str(exc)})

    return EventSourceResponse(gen())
