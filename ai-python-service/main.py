"""AI 微服务入口：FastAPI 应用。

当前为阶段一基础骨架，仅提供 /hello 健康测试接口。
后续在此挂载 RAG、Embedding、LLM 等路由。
"""
from dotenv import load_dotenv
from fastapi import FastAPI

# 加载 .env 环境变量（LLM API Key 等敏感配置，.env 已被 gitignore）
load_dotenv()

app = FastAPI(
    title="AI Python Service",
    description="AI 日志管理平台 - AI 微服务",
    version="0.1.0",
)


@app.get("/")
def root():
    return {"service": "ai-python-service", "status": "ok", "docs": "/docs"}


@app.get("/hello")
def hello():
    return {"message": "Hello from AI Python Service"}
