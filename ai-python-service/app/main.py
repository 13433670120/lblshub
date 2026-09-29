"""FastAPI 应用入口。

第 1 轮：提供 ``/`` 与 ``/health`` 健康检查接口 + 基础日志初始化。
后续轮次在此挂载 AI 功能路由（检索、对话、评估等）。

启动方式：``uvicorn app.main:app --reload``
"""
from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings
from app.core.logging import setup_logging


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.service.log_level)

    app = FastAPI(
        title="AI Python Service",
        description="AI 日志管理平台 - AI 微服务（RAG 检索 + LLM 生成）",
        version="0.2.0",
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

    return app


app = create_app()
