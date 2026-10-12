"""第 4A 轮验证脚本（5 条功能链路 + 接口模型）。

覆盖（用 fake 打桩，不 import 重检索依赖 torch/chromadb，也不调用真实 LLM，秒级跑完）：
  1. 统一返回体 Result + ChatType 枚举 + 请求模型校验（含空白串 / 时间区间）
  2. Prompt 渲染 render_prompt（只替换占位符、保留花括号）
  3. 5 条 services 链路：
     - 检索类：引用溯源、时间范围解析（含倒置区间报错）、关注点、流式 token 产出
     - 生成类：message 拼接与 LLM 调用（fake）
  4. SSE 事件打包 _sse

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round4a.py

真实端到端验证（需真实 LLM Key + 本地模型，启动服务后）：
    uvicorn app.main:app --reload
    参考 docs/PythonAI接口清单.md 的 curl 示例逐条测试。
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SAMPLE_DOCS = [
    {
        "id": "d1",
        "document": "今天学习了 Java Stream 流式编程",
        "metadata": {"tag": "java", "log_type": "学习", "timestamp": 1750000000},
        "score": 0.9,
        "source": "vector+bm25",
    },
    {
        "id": "d2",
        "document": "修复了登录接口 NPE 空指针问题",
        "metadata": {"tag": "java", "log_type": "问题", "timestamp": 1750100000},
        "score": 0.8,
        "source": "bm25",
    },
]

FAKE_TOKENS = ["这是", "模拟", "流式", "回答"]


class FakeLLM:
    def chat(self, messages, temperature=None, max_tokens=None):
        return "这是模拟回答"

    def stream_chat(self, messages, temperature=None, max_tokens=None):
        yield from FAKE_TOKENS


def _patch_llm(module) -> None:
    mock.patch.object(module, "get_llm_client", return_value=FakeLLM()).start()


def test_schemas() -> None:
    from pydantic import ValidationError

    from app.schemas.chat import ChatType, KnowledgeQARequest, SummaryRequest
    from app.schemas.common import Result

    assert {c.value for c in ChatType} == {
        "knowledge_qa", "summary", "log_generate", "code_analysis", "api_doc",
    }, "ChatType 枚举应为 5 类"

    ok = Result.ok(data={"a": 1})
    assert ok.code == 200 and ok.message == "操作成功" and ok.data == {"a": 1}
    fail = Result.fail(code=400, message="参数错误")
    assert fail.code == 400 and fail.data is None

    assert KnowledgeQARequest(query="Java Stream 怎么用").query == "Java Stream 怎么用"
    for q in ("", "   "):
        try:
            KnowledgeQARequest(query=q)
            raise AssertionError(f"query={q!r} 应触发校验失败")
        except AssertionError:
            raise
        except ValidationError:
            pass
    # 空白串 strip 后应通过并得到去空格的值
    assert KnowledgeQARequest(query="  你好  ").query == "你好"

    # 复盘倒置时间区间应被拒绝
    try:
        SummaryRequest(start_time=200, end_time=100)
        raise AssertionError("start_time > end_time 应触发校验失败")
    except AssertionError:
        raise
    except ValidationError:
        pass

    print("[schemas] 统一返回体 + ChatType 枚举 + 校验(含空白串/时间区间) OK")


def test_render_prompt() -> None:
    from app.core.prompts import render_prompt

    out = render_prompt("你好 {name}，见 {other} {unrelated}", name="世界")
    assert out == "你好 世界，见 {other} {unrelated}", out

    # 含 JSON 花括号的模板：只替换 {query}，其余花括号原样保留
    json_tpl = '输出 JSON：{"code": 200}，问题：{query}'
    out2 = render_prompt(json_tpl, query="怎么用")
    assert out2 == '输出 JSON：{"code": 200}，问题：怎么用', out2
    print("[prompts] render_prompt OK")


def test_knowledge_qa() -> None:
    from app.services import knowledge_qa as svc

    _patch_llm(svc)
    # 打桩检索（返回固定 docs），避免 import 重检索依赖
    mock.patch.object(svc, "retrieve_docs", return_value=SAMPLE_DOCS).start()

    result = svc.answer("Java Stream 怎么用")
    assert result.answer == "这是模拟回答"
    assert len(result.citations) == 2
    assert result.citations[0]["id"] == "d1"

    citations, tokens = svc.stream_answer("Java Stream 怎么用")
    assert len(citations) == 2
    assert list(tokens) == FAKE_TOKENS

    msgs = svc.build_messages("Java Stream 怎么用", SAMPLE_DOCS)
    assert msgs[0]["role"] == "system"
    assert "Java Stream 怎么用" in msgs[1]["content"]      # {query} 已注入
    assert "[1]" in msgs[1]["content"]                     # 编号上下文已注入
    print("[knowledge_qa] 非流式 + 引用溯源 + 流式 OK")


def test_summary() -> None:
    from app.services import summary as svc

    _patch_llm(svc)

    def fake_retrieve(period, tags, log_type, start_time, end_time, focus):
        # 复用真实的时间范围解析，但不 import 重检索依赖，返回固定 docs
        start, end = svc.resolve_time_range(period, start_time, end_time)
        return start, end, SAMPLE_DOCS

    mock.patch.object(svc, "_retrieve", side_effect=fake_retrieve).start()

    start, end = svc.resolve_time_range("week")
    assert end - start == 7 * 86400
    start_m, end_m = svc.resolve_time_range("month")
    assert end_m - start_m == 30 * 86400

    # 倒置区间应抛 ValueError
    try:
        svc.resolve_time_range("week", start_time=200, end_time=100)
        raise AssertionError("倒置区间应抛 ValueError")
    except AssertionError:
        raise
    except ValueError:
        pass

    result = svc.summarize("week", start_time=1750000000, end_time=1750086400, focus="Java")
    assert result.summary == "这是模拟回答"
    assert result.start_time == 1750000000 and result.end_time == 1750086400
    assert result.focus == "Java"
    assert len(result.citations) == 2

    citations, tokens, meta = svc.stream_summary("week", focus="Java")
    assert len(citations) == 2
    assert list(tokens) == FAKE_TOKENS
    assert meta["period"] == "week" and meta["focus"] == "Java"
    assert meta["start_time"] <= meta["end_time"]

    # focus 应写入 message
    msgs = svc.build_messages("week", 1750000000, 1750086400, SAMPLE_DOCS, focus="Java")
    assert "Java" in msgs[1]["content"]
    print("[summary] 时间范围解析 + 关注点 + 非流式 + 流式(meta) OK")


def test_generators() -> None:
    from app.services import api_doc, code_analysis, log_generate

    for svc, inp in [
        (log_generate, {"description": "今天写了登录接口"}),
        (code_analysis, {"code": "NullPointerException at UserService.login"}),
        (api_doc, {"code": "GET /api/user/list 返回用户列表"}),
    ]:
        _patch_llm(svc)
        assert svc.generate(**inp) == "这是模拟回答"
        assert list(svc.stream_generate(**inp)) == FAKE_TOKENS
    print("[生成类] log_generate / code_analysis / api_doc OK")


def test_sse() -> None:
    from app.routers import _sse

    evt = _sse("delta", {"content": "你"})
    assert evt["event"] == "delta"
    assert evt["data"] == '{"content": "你"}'
    print("[sse] 事件打包 OK")


if __name__ == "__main__":
    test_schemas()
    test_render_prompt()
    test_knowledge_qa()
    test_summary()
    test_generators()
    test_sse()
    print("\n[全部通过] 第 4A 轮验证完成")
