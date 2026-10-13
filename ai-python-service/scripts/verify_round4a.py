"""第 4A 轮验证脚本（5 条功能链路 + 接口模型）。

覆盖（用 fake 打桩，不 import 重检索依赖 torch/chromadb，也不调用真实 LLM，秒级跑完）：
  1. 统一返回体 Result + ChatType 枚举 + 请求模型校验（含空白串 / 时间区间）
  2. Prompt 渲染 render_prompt（只替换占位符、保留花括号）
  3. 5 条 services 链路：
     - 检索类：引用溯源、时间范围解析（含倒置区间报错）、关注点、流式 token 产出
     - 生成类（日志生成/接口文档）：message 拼接与 LLM 调用（fake）
     - 代码分析（检索增强）：历史案例召回 + 元信息提取 + 流式（fake）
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

# 历史报错案例（raw 检索结果形状，供 code_analysis 打桩）
SAMPLE_ERROR_CASES = [
    {
        "id": "e1",
        "document": "异常类型：NullPointerException\n错误指纹：空指针：对象未判空\n根因：对象未判空\n解决方案：判空兜底",
        "metadata": {
            "error_type": "NullPointerException",
            "fingerprint": "空指针：对象未判空",
            "count": 2,
            "root_cause": "对象未判空",
            "solution": "判空兜底",
        },
        "score": 0.9,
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
    from app.services import api_doc, log_generate

    for svc, inp in [
        (log_generate, {"description": "今天写了登录接口"}),
        (api_doc, {"code": "GET /api/user/list 返回用户列表"}),
    ]:
        _patch_llm(svc)
        assert svc.generate(**inp) == "这是模拟回答"
        assert list(svc.stream_generate(**inp)) == FAKE_TOKENS
    print("[生成类] log_generate / api_doc OK")


def test_code_analysis() -> None:
    from app.services import code_analysis as svc

    class FakeAnalysisLLM:
        """分析返回普通文本；提取返回 JSON（按 system 里是否含「归档」区分）。

        提取故意返回中文 error_type「空指针」，验证正则提取的英文类名优先于 LLM。
        """

        def chat(self, messages, temperature=None, max_tokens=None):
            sys_content = messages[0]["content"] if messages else ""
            if "归档" in sys_content:
                return '{"error_type":"空指针","fingerprint":"空指针：对象未判空","root_cause":"对象未判空","solution":"判空兜底"}'
            return "这是模拟分析"

        def stream_chat(self, messages, temperature=None, max_tokens=None):
            yield from FAKE_TOKENS

    mock.patch.object(svc, "get_llm_client", return_value=FakeAnalysisLLM()).start()
    mock.patch.object(svc, "_retrieve_history", return_value=SAMPLE_ERROR_CASES).start()

    result = svc.analyze("java.lang.NullPointerException at UserService.login")
    assert result.content == "这是模拟分析"
    assert result.error_type == "NullPointerException"  # 正则优先，覆盖 LLM 的「空指针」
    assert result.fingerprint == "空指针：对象未判空"
    assert len(result.related_errors) == 1
    assert result.related_errors[0]["count"] == 2

    related, meta, tokens = svc.stream_analyze("java.lang.NullPointerException at UserService.login")
    assert list(tokens) == FAKE_TOKENS
    assert meta["error_type"] == "NullPointerException"
    assert len(related) == 1

    # 提取 JSON 容错：非 JSON 输出应回退兜底
    assert svc._parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert svc._parse_json('{"a": {"b": 1}}') == {"a": {"b": 1}}   # 嵌套 JSON 不截断
    assert svc._parse_json("不是 json") == {}
    print("[code-analysis] 检索增强 + error_type 正则提取 + 流式 OK")


def test_error_archive() -> None:
    from app.services import error_archive as ea
    from app.services._base import extract_exception_type

    # 正则提取异常类名（error_type 归并键来源）
    assert extract_exception_type("java.lang.NullPointerException\n at LoginService.check") == "NullPointerException"
    assert extract_exception_type("SocketTimeoutException: Read timed out") == "SocketTimeoutException"
    assert extract_exception_type("网络连接失败，无异常类名") == ""

    # 归并键 error_type 兜底：传入优先 → 正则提取 → 未知错误
    assert ea.resolve_error_type("java.lang.NullPointerException", None) == "NullPointerException"
    assert ea.resolve_error_type("java.lang.NullPointerException", "超时") == "超时"  # 传入优先
    assert ea.resolve_error_type("无异常类名", None) == "未知错误"
    print("[error-archive] error_type 正则提取 + 归并键兜底 OK")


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
    test_code_analysis()
    test_error_archive()
    test_sse()
    print("\n[全部通过] 第 4A 轮验证完成")
