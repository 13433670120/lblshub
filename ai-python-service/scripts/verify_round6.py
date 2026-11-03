"""第 6 轮验证脚本（工程治理 - 可观测 + 配置化）。

覆盖（全部秒级、不调用真实 LLM / 本地模型 / 网络）：
  1. tracing 模块：traceId 生成 + span 计时 + token 累计 + to_dict + emit 幂等
  2. 配置热加载：改 config.yaml（temp 文件）后 get_settings() 即时反映，无需重启
  3. contextvar 传播：中间件 new_trace 的 trace 能被线程池里的同步端点读到（可观测的基础前提）
  4. 中间件：白名单降噪（非 /api/ai 不追踪）+ 非流式回写 X-Trace-Id/X-Trace-Info + 结构化 JSON trace 日志

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round6.py

真实端到端验证（需真实 LLM Key + 本地模型，启动服务后）：
    uvicorn app.main:app --reload
    curl -i http://localhost:8000/api/ai/...    # 看 X-Trace-Id / X-Trace-Info 响应头与 trace JSON 日志
"""
from __future__ import annotations

import io
import json
import logging
import sys
import tempfile
import time
from pathlib import Path

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_tracing() -> None:
    from app.utils import tracing

    trace = tracing.new_trace(chat_type="knowledge_qa")
    assert tracing.get_trace() is trace

    with tracing.span("retrieval") as meta:
        meta["recall_count"] = 3
    tracing.record_stage("llm", 12.34, model="deepseek-chat")
    tracing.record_tokens(prompt=10, completion=20, total=30)

    d = trace.to_dict()
    assert d["trace_id"], "trace_id 不能为空"
    assert d["chat_type"] == "knowledge_qa"
    assert d["tokens"] == {"prompt": 10, "completion": 20, "total": 30}
    assert len(d["stages"]) == 2
    assert d["stages"][0]["name"] == "retrieval" and d["stages"][0]["recall_count"] == 3
    assert d["stages"][1]["name"] == "llm" and d["stages"][1]["model"] == "deepseek-chat"
    assert "duration_ms" in d

    # emit 幂等：同一 trace 只标记一次、只输出一次
    tracing.emit_trace(trace)
    tracing.emit_trace(trace)
    assert trace.emitted
    print("[tracing] traceId + span + token + to_dict + emit 幂等 OK")


def test_config_hot_reload() -> None:
    import app.config as config

    original_path = config.CONFIG_YAML_PATH
    tmp_dir = Path(tempfile.mkdtemp(prefix="round6_cfg_"))
    tmp_yaml = tmp_dir / "config.yaml"

    def _write(top_k: int, temperature: float, prompt: str) -> None:
        tmp_yaml.write_text(
            f"retrieval:\n  top_k: {top_k}\n"
            f"llm:\n  temperature: {temperature}\n"
            f"prompts:\n  knowledge_qa_system: {prompt}\n",
            encoding="utf-8",
        )

    try:
        config.CONFIG_YAML_PATH = tmp_yaml
        config._cache.clear()

        _write(7, 0.1, "V1系统提示词")
        s1 = config.get_settings()
        assert s1.retrieval.top_k == 7
        assert s1.llm.temperature == 0.1
        assert s1.prompts.knowledge_qa_system == "V1系统提示词"

        # 缓存命中：mtime 未变时返回同一对象
        assert config.get_settings() is s1

        time.sleep(0.02)  # 保证 mtime 变化
        _write(99, 0.9, "V2系统提示词")
        s2 = config.get_settings()
        assert s2.retrieval.top_k == 99, "检索 top_k 应热加载"
        assert s2.llm.temperature == 0.9, "模型 temperature 应热加载"
        assert s2.prompts.knowledge_qa_system == "V2系统提示词", "Prompt 模板应热加载"
        assert s2 is not s1
        print("[config] 检索参数 / 模型参数 / Prompt 模板热加载 OK")
    finally:
        config.CONFIG_YAML_PATH = original_path
        config._cache.clear()


def test_contextvar_propagation() -> None:
    """验证中间件里 new_trace 的 trace 能被线程池中的同步端点读到（可观测的基础前提）。"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.utils import tracing

    app = FastAPI()

    @app.middleware("http")
    async def _mw(request, call_next):
        trace = tracing.new_trace()
        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace.trace_id
        return response

    @app.get("/whoami")
    def whoami() -> dict:
        t = tracing.get_trace()
        return {"trace_id": t.trace_id if t else None}

    with TestClient(app) as client:
        resp = client.get("/whoami")

    assert resp.json()["trace_id"] == resp.headers["X-Trace-Id"], "contextvar 应贯穿中间件->线程池端点"
    print("[middleware] contextvar 传播（中间件 -> 线程池端点）OK")


def test_finish_stream() -> None:
    """验证 SSE 流式收尾：done 前追加 trace 事件（携带完整 traceInfo），无 trace 时只发 done。"""
    from app.routers import _finish_stream
    from app.utils import tracing

    tracing.new_trace(chat_type="knowledge_qa")
    events = list(_finish_stream())
    assert [e["event"] for e in events] == ["trace", "done"]
    trace_data = json.loads(events[0]["data"])
    assert trace_data["trace_id"] and trace_data["chat_type"] == "knowledge_qa"
    assert {"duration_ms", "tokens", "stages"} <= set(trace_data.keys())

    # 无 trace 上下文（脚本直接驱动生成器）时只发 done，不抛错
    tracing._TRACE_VAR.set(None)
    assert [e["event"] for e in _finish_stream()] == ["done"]
    print("[routers] SSE 流式 trace 事件（trace -> done）+ 无 trace 兜底 OK")


def test_middleware() -> None:
    from fastapi.testclient import TestClient

    from app.main import app  # 触发 create_app（读取真实 config.yaml + 注册 trace 中间件）

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(logging.Formatter("%(message)s"))
    trace_logger = logging.getLogger("app.trace")
    trace_logger.addHandler(handler)
    trace_logger.setLevel(logging.INFO)

    with TestClient(app) as client:
        # 非业务路径（/、/health）：白名单跳过，不产出 trace 头 / 日志
        for path in ("/", "/health"):
            r = client.get(path)
            assert r.status_code == 200
            assert "X-Trace-Id" not in r.headers, f"{path} 不应带 X-Trace-Id（白名单跳过）"
            assert "X-Trace-Info" not in r.headers

        # 业务路径（非流式；用不存在的 /api/ai/* 触发 404 也走中间件，避免拉起真实 LLM/模型）
        r = client.post("/api/ai/__round6_probe__", json={})
        assert r.status_code == 404
        trace_id = r.headers.get("X-Trace-Id")
        assert trace_id, "业务路径应带 X-Trace-Id 头"
        trace_info = r.headers.get("X-Trace-Info")
        assert trace_info, "非流式业务路径应带 X-Trace-Info 头"
        info = json.loads(trace_info)
        assert info["trace_id"] == trace_id

    logs = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
    parsed = [json.loads(ln) for ln in logs]
    assert len(parsed) == 1, f"白名单应只产出 1 条业务 trace 日志，实际 {len(parsed)} 条"
    p = parsed[0]
    assert p["trace_id"] == trace_id
    assert {"trace_id", "chat_type", "duration_ms", "tokens", "stages"} <= set(p.keys())
    print("[middleware] 白名单降噪 + 非流式 X-Trace-Id/X-Trace-Info 头 + 结构化 trace 日志 OK")


if __name__ == "__main__":
    test_tracing()
    test_config_hot_reload()
    test_contextvar_propagation()
    test_finish_stream()
    test_middleware()
    print("\n[全部通过] 第 6 轮验证完成")
