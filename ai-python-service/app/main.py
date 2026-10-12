"""FastAPI 应用入口。

第 1 轮：提供 ``/`` 与 ``/health`` 健康检查接口 + 基础日志初始化。
第 4A 轮：挂载 AI 功能路由（/api/ai/*），并注册统一异常处理
（校验失败 -> 400，未捕获异常 -> 500，均返回统一 Result 结构）。

启动方式：``uvicorn app.main:app --reload``
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.core.logging import setup_logging
from app.routers import router as ai_router
from app.schemas.common import Result

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.service.log_level)

    app = FastAPI(
        title="AI Python Service",
        description="AI 日志管理平台 - AI 微服务（RAG 检索 + LLM 生成）",
        version="0.3.0",
    )

    @app.get("/")
    def root() -> dict[str, str]:
        return {"service": "ai-python-service", "status": "ok", "docs": "/docs"}

    @app.get("/health")
    def health() -> dict[str, str]:
        # 仅暴露非敏感信息，验证「改配置切模型」是否生效
        return {
            "status": "ok",
            "llm_model": settings.llm.model,
            "llm_base_url": settings.llm.base_url,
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

    app.include_router(ai_router)
    return app


app = create_app()
