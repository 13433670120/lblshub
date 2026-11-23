"""FastAPI 应用入口。

第 1 轮：提供 ``/`` 与 ``/health`` 健康检查接口 + 基础日志初始化。
第 4A 轮：挂载 AI 功能路由（/api/ai/*），并注册统一异常处理
（校验失败 -> 400，未捕获异常 -> 500，均返回统一 Result 结构）。

启动方式：``uvicorn app.main:app --reload``
"""
from __future__ import annotations

import json
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.core.logging import setup_logging
from app.routers import router as ai_router
from app.schemas.common import Result
from app.utils import tracing

logger = logging.getLogger(__name__)


def _chat_type_from_path(path: str) -> str:
    """按请求路径给 trace 一个初始 chat_type（直接命中 5 条链路时）；统一入口 /chat 由路由回填。"""
    for keyword, chat_type in (
        ("knowledge-qa", "knowledge_qa"),
        ("summary", "summary"),
        ("log-generate", "log_generate"),
        ("code-analysis", "code_analysis"),
        ("api-doc", "api_doc"),
    ):
        if keyword in path:
            return chat_type
    return ""


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.service.log_level)

    app = FastAPI(
        title="AI Python Service",
        description="个人工作日志与文档管理平台 - AI 微服务（RAG 检索 + LLM 生成）",
        version="0.3.0",
    )

    @app.get("/")
    def root() -> dict[str, str]:
        return {"service": "ai-python-service", "status": "ok", "docs": "/docs"}

    @app.get("/health")
    def health() -> dict[str, str]:
        # 仅暴露非敏感信息，验证「改配置切模型」是否生效（每次现取，反映热加载后的最新值）
        llm = get_settings().llm
        return {
            "status": "ok",
            "llm_model": llm.model,
            "llm_base_url": llm.base_url,
        }

    # 入参校验失败 -> 400（覆盖 FastAPI 默认的 422，统一 Result 结构）
    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        # 附上首个校验错误的字段与原因，便于阶段四联调定位（不泄漏堆栈）
        message = "参数校验失败"
        if exc.errors():
            err = exc.errors()[0]
            loc = ".".join(str(p) for p in err.get("loc", []) if p != "body")
            message = f"参数校验失败: {loc} - {err.get('msg', '')}" if loc else f"参数校验失败: {err.get('msg', '')}"
        return JSONResponse(
            status_code=400,
            content=Result.fail(400, message).model_dump(),
        )

    # HTTP 异常（404 等）透传原始状态码
    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=Result.fail(exc.status_code, str(exc.detail)).model_dump(),
        )

    # 未捕获异常（LLM / 检索 / 其他）-> 500，不向调用方泄漏堆栈
    @app.exception_handler(Exception)
    async def generic_exc_handler(request: Request, exc: Exception):
        logger.exception("未捕获异常：%s", exc)
        return JSONResponse(
            status_code=500,
            content=Result.fail(500, "AI 服务内部错误").model_dump(),
        )

    @app.middleware("http")
    async def trace_middleware(request: Request, call_next):
        """traceId 全链路追踪中间件（第 6 轮）。

        - 只对 ``/api/ai/*`` 业务接口做追踪；``/health``、``/docs``、``/openapi.json`` 等
          非业务路径直接透传，避免为探活/文档请求产出无意义的 trace 日志（降噪）。
        - 每次请求开始生成 trace，优先复用上游（阶段四 Java）通过 ``X-Trace-Id`` 请求头传入的 id。
        - 响应头回写 ``X-Trace-Id``；非流式附带 ``X-Trace-Info``（完整 traceInfo JSON，供阶段四落库）。
        - 请求结束（流式在流结束后）输出结构化 JSON trace 日志。
        """
        if not request.url.path.startswith("/api/ai"):
            return await call_next(request)

        trace = tracing.new_trace(chat_type=_chat_type_from_path(request.url.path))
        incoming = request.headers.get("X-Trace-Id")
        if incoming:
            trace.trace_id = incoming  # 复用上游 traceId，贯穿 Java→Python 全链路

        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace.trace_id

        # 用 content-type 判定流式/非流式（不能用 hasattr(body_iterator)：
        # BaseHTTPMiddleware 对非流式响应也会包装出 body_iterator，导致误判进流式分支）。
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            # SSE 流式：body 在中间件返回后才真正消费，token 用量到流结束才完整；
            # 包一层 body_iterator，在流结束后再输出 trace 日志（此时信息才齐）。
            original = response.body_iterator

            async def _wrap():
                try:
                    async for chunk in original:
                        yield chunk
                finally:
                    tracing.emit_trace(trace)

            response.body_iterator = _wrap()
        else:
            # 非流式：业务已跑完，trace 完整，附上 traceInfo 头供阶段四落库 ai_chat_record.traceInfo
            response.headers["X-Trace-Info"] = json.dumps(trace.to_dict(), ensure_ascii=True)
            tracing.emit_trace(trace)

        return response

    app.include_router(ai_router)
    return app


app = create_app()
