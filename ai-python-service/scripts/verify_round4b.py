"""第 4B 轮验证脚本（LangGraph 意图路由 + 统一入口）。

覆盖（用 fake 打桩，不 import 重检索依赖 torch/chromadb，也不调用真实 LLM，秒级跑完）：
  1. 意图路由 router：别名归一化 + LLM 分类（fake）
  2. 统一请求 ChatRequest 校验（query 必填规则 / 时间区间）
  3. LangGraph 状态图：5 类显式 chatType 直连 + 未指定时意图分类命中（fake classify）
  4. 统一入口 run_chat 非流式归一化输出（content / citations / meta / related_errors）
  5. stream_chat 流式分派（前置事件 + token 迭代器）

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round4b.py

真实端到端验证（需真实 LLM Key + 本地模型，启动服务后）：
    uvicorn app.main:app --reload
    参考 docs/PythonAI接口清单.md 第 6 节统一入口的 curl 示例逐条测试。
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


def _patch_services() -> None:
    """打桩 LLM（非流式走 fallback、流式走各 service）+ 禁用缓存 + 打桩检索。

    第 7 轮起非流式链路经 ``fallback.call_llm/try_llm`` 调用 LLM（内部用 fallback 模块
    自己 import 的 ``get_llm_client``），流式链路则在各 service 模块内直接用各自 import 的
    ``get_llm_client``，故需分别打桩；同时关闭结果缓存，保证打桩结果确定性（不受 Redis 命中影响）。
    """
    from app.services import api_doc, code_analysis, knowledge_qa, log_generate, summary
    from app.utils import cache as result_cache
    from app.utils import fallback

    mock.patch.object(fallback, "get_llm_client", return_value=FakeLLM()).start()
    for mod in (knowledge_qa, summary, log_generate, code_analysis, api_doc):
        mock.patch.object(mod, "get_llm_client", return_value=FakeLLM()).start()
    mock.patch.object(result_cache, "get_result_cache", return_value=None).start()

    mock.patch.object(knowledge_qa, "retrieve_docs", return_value=SAMPLE_DOCS).start()

    def fake_summary_retrieve(period, tags, log_type, start_time, end_time, focus):
        # 复用真实时间范围解析，但不 import 重检索依赖，返回固定 docs
        start, end = summary.resolve_time_range(period, start_time, end_time)
        return start, end, SAMPLE_DOCS

    mock.patch.object(summary, "_retrieve", side_effect=fake_summary_retrieve).start()
    mock.patch.object(code_analysis, "_retrieve_history", return_value=SAMPLE_ERROR_CASES).start()


def test_router() -> None:
    from app.utils import fallback
    from app.workflow import router

    # 别名归一化：英文枚举 / 中文 / 近义说法 / 带前后缀 / 无法识别
    assert router.normalize_intent("knowledge_qa") == "knowledge_qa"
    assert router.normalize_intent("知识问答") == "knowledge_qa"
    assert router.normalize_intent("复盘总结") == "summary"
    assert router.normalize_intent("接口文档") == "api_doc"
    assert router.normalize_intent("  分类：summary  ") == "summary"
    assert router.normalize_intent("不是任何类别") is None
    assert router.normalize_intent("") is None

    # 关键词兜底：LLM 失败/不可用时按明显关键词合理路由
    assert router.keyword_classify("帮我总结一下本周的开发日志") == "summary"
    assert router.keyword_classify("java.lang.NullPointerException 怎么修") == "code_analysis"
    assert router.keyword_classify("帮我写一份接口文档") == "api_doc"
    assert router.keyword_classify("帮我生成一条开发日志") == "log_generate"
    assert router.keyword_classify("今天天气怎么样") is None

    # LLM 分类：fake 返回枚举名 -> 命中
    class ClassifyFakeLLM(FakeLLM):
        def chat(self, messages, temperature=None, max_tokens=None):
            return "code_analysis"

    mock.patch.object(fallback, "get_llm_client", return_value=ClassifyFakeLLM()).start()
    assert router.classify_intent("这行报错怎么回事") == "code_analysis"

    # FakeLLM 返回乱码（非枚举）时：含「报错」关键词 -> 关键词兜底 code_analysis
    mock.patch.object(fallback, "get_llm_client", return_value=FakeLLM()).start()
    assert router.classify_intent("这行报错怎么回事") == "code_analysis"

    # 乱码 + 无关键词 -> 落到默认兜底 knowledge_qa
    assert router.classify_intent("今天天气怎么样") == "knowledge_qa"
    print("[router] 别名归一化 + 关键词兜底 + LLM 意图分类 OK")


def test_chat_request_schema() -> None:
    from pydantic import ValidationError

    from app.schemas.chat import ChatRequest, ChatType

    # query 必填（summary 除外）
    ChatRequest(query="Java Stream 怎么用")
    req = ChatRequest(chat_type="summary", query="")
    assert req.query == "" and req.chat_type == ChatType.summary

    # 非 summary 链路 query 为空应被拒绝
    for ct in ("knowledge_qa", "log_generate", "code_analysis", "api_doc"):
        try:
            ChatRequest(chat_type=ct, query="")
            raise AssertionError(f"chat_type={ct} query 为空应触发校验失败")
        except AssertionError:
            raise
        except ValidationError:
            pass

    # 时间区间倒置应被拒绝
    try:
        ChatRequest(query="x", start_time=200, end_time=100)
        raise AssertionError("start_time > end_time 应触发校验失败")
    except AssertionError:
        raise
    except ValidationError:
        pass

    # 长度上限：knowledge_qa/log_generate 复用 4A 的 2000；统一上限 20000
    try:
        ChatRequest(chat_type="knowledge_qa", query="x" * 2001)
        raise AssertionError("knowledge_qa query > 2000 应触发校验失败")
    except AssertionError:
        raise
    except ValidationError:
        pass
    try:
        ChatRequest(query="x" * 20001)
        raise AssertionError("query > 20000 应触发校验失败")
    except AssertionError:
        raise
    except ValidationError:
        pass
    print("[schemas] ChatRequest 校验（query 必填 / 时间区间 / 长度上限）OK")


def test_graph_explicit_route() -> None:
    from app.schemas.chat import ChatType
    from app.workflow import graph

    _patch_services()

    # 5 类显式 chatType 直连，均应命中对应链路节点、产出归一化 content
    cases = {
        "knowledge_qa": ({"query": "Java Stream 怎么用"}, {"citations": 2, "meta": False}),
        "summary": ({"query": "", "period": "week", "focus": "Java"}, {"citations": 2, "meta": True}),
        "log_generate": ({"query": "今天写了登录接口"}, {"citations": 0, "meta": False}),
        "code_analysis": (
            {"query": "java.lang.NullPointerException at UserService.login"},
            {"citations": 0, "meta": True, "related": 1},
        ),
        "api_doc": ({"query": "GET /api/user/list 返回用户列表"}, {"citations": 0, "meta": False}),
    }
    for chat_type, (kwargs, expect) in cases.items():
        state = graph.build_state(ChatType(chat_type), **kwargs)
        outcome = graph.run_chat(state)
        assert outcome.chat_type == chat_type, (chat_type, outcome.chat_type)
        assert outcome.content == "这是模拟回答"
        assert len(outcome.citations) == expect["citations"], (chat_type, outcome.citations)
        if expect["meta"]:
            assert outcome.meta, (chat_type, outcome.meta)
        else:
            assert outcome.meta == {}, (chat_type, outcome.meta)
        if "related" in expect:
            assert len(outcome.related_errors) == expect["related"]
            assert outcome.related_errors[0]["count"] == 2
            assert outcome.meta["error_type"] == "NullPointerException"
    print("[graph] 5 类显式 chatType 直连路由 OK")


def test_graph_implicit_route() -> None:
    from app.workflow import graph

    # 未指定 chatType：走 classify 节点（patch 成固定分类 api_doc）
    mock.patch.object(graph, "classify_intent", return_value="api_doc").start()

    state = graph.build_state(None, query="帮我生成这个接口的文档")
    outcome = graph.run_chat(state)
    assert outcome.chat_type == "api_doc"
    assert outcome.content == "这是模拟回答"
    assert outcome.citations == [] and outcome.meta == {}

    # 直接验证条件边分流函数 _route 返回 chatType 字符串（节点名）
    assert graph._route({"chat_type": "summary"}) == "summary"

    # 防御性：非法 chatType 直构 state 时 _route 应抛明确 ValueError（而非 langgraph 内部错）
    try:
        graph._route({"chat_type": "unknown_type"})
        raise AssertionError("未知 chatType 应抛 ValueError")
    except AssertionError:
        raise
    except ValueError:
        pass
    print("[graph] 未指定 chatType 意图分类命中 + 条件边分流 + 非法类型兜底 OK")


def test_stream() -> None:
    from app.schemas.chat import ChatType
    from app.workflow import graph

    _patch_services()

    # 各链路流式：前置事件 + token 迭代器
    cases = {
        "knowledge_qa": ({"query": "Java Stream 怎么用"}, {"citations", "tokens"}),
        "summary": ({"query": "", "period": "week"}, {"meta", "citations", "tokens"}),
        "log_generate": ({"query": "今天写了登录接口"}, {"tokens"}),
        "code_analysis": ({"query": "java.lang.NullPointerException"}, {"meta", "related_errors", "tokens"}),
        "api_doc": ({"query": "GET /api/user/list"}, {"tokens"}),
    }
    for chat_type, (kwargs, expect_keys) in cases.items():
        state = graph.build_state(ChatType(chat_type), **kwargs)
        outcome = graph.stream_chat(state)
        assert outcome.chat_type == chat_type
        assert set(outcome.preamble.keys()) == (expect_keys - {"tokens"}), (chat_type, outcome.preamble.keys())
        assert list(outcome.tokens) == FAKE_TOKENS, chat_type

    # 流式隐式分类：patch classify 成 summary，验证经路由分派到 summary 流式
    mock.patch.object(graph, "classify_intent", return_value="summary").start()
    state = graph.build_state(None, query="帮我总结本周工作")
    outcome = graph.stream_chat(state)
    assert outcome.chat_type == "summary"
    assert "meta" in outcome.preamble and "citations" in outcome.preamble
    assert list(outcome.tokens) == FAKE_TOKENS
    print("[graph] stream_chat 5 类流式分派 + 隐式分类流式 OK")


if __name__ == "__main__":
    test_router()
    test_chat_request_schema()
    test_graph_explicit_route()
    test_graph_implicit_route()
    test_stream()
    print("\n[全部通过] 第 4B 轮验证完成")
