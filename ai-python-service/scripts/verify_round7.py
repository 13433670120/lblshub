"""第 7 轮验证脚本（工程治理 - Redis 结果缓存 + LLM 降级）。

覆盖（除 Redis 集成用例外均不调用真实 LLM / 本地模型，秒级可重复）：
  1. build_key：确定性 + chat_type / 输入区分 + 服务层 tags 顺序归一化
  2. fallback：try_llm 失败降级 / 检索结果降级 / 兜底提示 / 空检索 / 流式降级
  3. fallback 阶段写入 trace（与第 6 轮可观测打通）
  4. Redis 集成：相同问题第二次命中缓存不消耗 token（不调用 LLM）
  5. Redis 集成：降级结果不缓存（LLM 恢复后重新调用）
  6. 端点级：模拟 LLM 超时，降级返回 200 + 检索结果（不抛 500）

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round7.py

真实端到端验证（需真实 LLM Key + 本地模型，启动服务后）：
    uvicorn app.main:app --reload
    curl -i http://localhost:8000/api/ai/knowledge-qa -H 'Content-Type: application/json' -d '{"query":"..."}'
    # 相同问题连发两次，观察第二次响应头 / trace 日志里 llm 阶段不再出现（命中缓存）
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _redis_available() -> bool:
    import redis as redis_lib

    from app.config import get_settings

    try:
        r = redis_lib.Redis.from_url(
            get_settings().cache.url, socket_connect_timeout=1, socket_timeout=1
        )
        r.ping()
        r.close()
        return True
    except Exception:
        return False


def test_build_key() -> None:
    from app.config import get_settings
    from app.services import summary
    from app.utils import cache as cache_mod

    a = cache_mod.build_key("knowledge_qa", {"query": "Q", "tags": []})
    b = cache_mod.build_key("knowledge_qa", {"query": "Q", "tags": []})
    assert a == b, "相同输入应得到相同 key"
    assert a.startswith(get_settings().cache.key_prefix + ":knowledge_qa:")

    c = cache_mod.build_key("knowledge_qa", {"query": "Q2", "tags": []})
    assert a != c, "不同问题应得到不同 key"

    d = cache_mod.build_key("log_generate", {"query": "Q", "tags": []})
    assert a != d, "不同 chat_type 应得到不同 key"

    # summary 仍用 tags 过滤（或关系），服务层已排序，顺序不同不影响 key
    k1 = summary._key("week", ["a", "b"], None, None, None, None)
    k2 = summary._key("week", ["b", "a"], None, None, None, None)
    assert k1 == k2, "tags 顺序不同应得到相同 key"
    print("[cache] build_key 确定性 + chat_type/输入区分 + tags 顺序归一化 OK")


def test_fallback() -> None:
    from unittest.mock import patch

    from app.config import get_settings
    from app.utils import fallback as fmod

    class TimeoutLLM:
        def chat(self, *a, **k):
            raise TimeoutError("模拟超时")

    docs = [{"document": "片段A"}, {"document": "片段B"}]

    with patch.object(fmod, "get_llm_client", return_value=TimeoutLLM()):
        # try_llm 失败返回 (None, exc) 且置位降级标记
        fmod.reset_degraded()
        text, exc = fmod.try_llm([{"role": "user", "content": "x"}])
        assert text is None and isinstance(exc, TimeoutError)
        assert fmod.is_degraded(), "try_llm 失败应置位降级标记"

        # 检索类链路：降级返回检索结果
        fmod.reset_degraded()
        out = fmod.call_llm("knowledge_qa", [{"role": "user", "content": "x"}], retrieval_docs=docs)
        assert "片段A" in out and "片段B" in out
        assert fmod.is_degraded()

        # 生成类链路：降级返回兜底提示
        fmod.reset_degraded()
        out2 = fmod.call_llm("log_generate", [{"role": "user", "content": "x"}])
        assert out2 == get_settings().fallback.generation_note
        assert fmod.is_degraded()

        # 空检索结果兜底
        assert fmod.fallback_from_retrieval([]) == (
            get_settings().fallback.retrieval_note + "\n\n（暂无检索结果）"
        )

        # 流式降级：中途断流补提示
        def bad_iter():
            yield "部分"
            raise RuntimeError("中途断流")

        parts = list(fmod.stream_with_fallback("log_generate", bad_iter()))
        assert "部分" in parts
        assert get_settings().fallback.stream_note in parts

    print("[fallback] try_llm / 检索结果降级 / 兜底提示 / 空检索 / 流式降级 OK")


def test_fallback_trace_stage() -> None:
    from unittest.mock import patch

    from app.utils import fallback as fmod
    from app.utils import tracing

    class TimeoutLLM:
        def chat(self, *a, **k):
            raise TimeoutError("x")

    tracing.new_trace(chat_type="log_generate")
    with patch.object(fmod, "get_llm_client", return_value=TimeoutLLM()):
        fmod.call_llm("log_generate", [{"role": "user", "content": "x"}])
    stages = [s.name for s in tracing.get_trace().stages]
    assert "fallback" in stages, "降级应写入 fallback 阶段到 trace"
    # 注：生产环境里真实 LLMClient.chat 的 span 会先记录超时的 llm 阶段（第 6 轮行为），
    # 再触发 fallback，形成「llm -> fallback」因果链；此处 fake LLM 绕过了真实客户端，故仅断言 fallback。
    print("[fallback] 降级阶段写入 trace 可观测 OK")


def test_build_key_config_sensitive() -> None:
    """缺口2 修复验证：配置指纹整块化——改 retrieval 参数（bm25_weight）后 key 应变化。"""
    import app.config as config

    from app.utils import cache as cache_mod

    original_path = config.CONFIG_YAML_PATH
    tmp_dir = Path(tempfile.mkdtemp(prefix="round7fix_cfg_"))
    tmp_yaml = tmp_dir / "config.yaml"

    def _write(bm25_weight: float) -> None:
        tmp_yaml.write_text(f"retrieval:\n  bm25_weight: {bm25_weight}\n", encoding="utf-8")

    try:
        config.CONFIG_YAML_PATH = tmp_yaml
        config._cache.clear()

        _write(0.15)
        k1 = cache_mod.build_key("knowledge_qa", {"query": "Q"})
        time.sleep(0.02)  # 保证 mtime 变化
        _write(0.5)
        k2 = cache_mod.build_key("knowledge_qa", {"query": "Q"})
        assert k1 != k2, "改了 retrieval.bm25_weight，缓存 key 应变化（证明整块入指纹生效）"
        print("[cache] 配置指纹整块化：改 bm25_weight 后 key 变化 OK")
    finally:
        config.CONFIG_YAML_PATH = original_path
        config._cache.clear()


def test_deserialize_tolerant() -> None:
    """缺口1 修复验证：from_dict 反序列化失败应视为未命中、落到 compute 重算，而非抛异常。"""
    from dataclasses import dataclass

    from app.utils import cache as cache_mod

    @dataclass
    class _Result:
        answer: str

    class BadCache:
        """模拟返回旧结构（与当前数据类不匹配）的缓存。"""

        def get(self, key):
            return {"unexpected": "structure"}

        def set(self, key, value):
            pass

    def compute() -> _Result:
        return _Result(answer="重算结果")

    def from_dict(d: dict):
        raise TypeError("missing required field")  # 模拟 XxxResult(**d) 结构不匹配

    result = cache_mod.cached_or_compute(BadCache(), "k", compute, from_dict)
    assert result.answer == "重算结果", "from_dict 失败应落到 compute 重算，而不是抛 500"
    print("[cache] from_dict 反序列化失败视为未命中、落到 compute 重算 OK")


def test_cache_integration() -> None:
    if not _redis_available():
        print("[cache] Redis 不可用，跳过缓存集成测试（需本地 Memurai / Docker Redis 6379）")
        return

    from unittest.mock import patch

    import redis as redis_lib

    from app.config import get_settings
    from app.services import knowledge_qa
    from app.utils import circuit_breaker as cb
    from app.utils import fallback as fmod

    # 重置熔断器：前面 fallback 测试连续失败会打开熔断，避免短路本测试的 LLM 调用
    cb.get_circuit_breaker().reset()

    docs = [{"document": "片段A", "id": "1", "score": 0.9, "source": "vector", "metadata": {}}]
    r = redis_lib.Redis.from_url(get_settings().cache.url, decode_responses=True)

    # 1) 相同问题第二次命中缓存，不消耗 token（不再调用 LLM）
    class OkLLM:
        def __init__(self):
            self.calls = 0

        def chat(self, *a, **k):
            self.calls += 1
            return "稳定回答"

    ok = OkLLM()
    q1 = f"缓存命中测试-{uuid4().hex[:8]}"
    key1 = knowledge_qa._key(q1, None, None, None)
    with patch.object(fmod, "get_llm_client", return_value=ok), patch.object(
        knowledge_qa, "retrieve_docs", return_value=docs
    ):
        r1 = knowledge_qa.answer(q1)
        r2 = knowledge_qa.answer(q1)
    assert ok.calls == 1, f"第二次应命中缓存不再调用 LLM，实际调用 {ok.calls} 次"
    assert r1.answer == r2.answer == "稳定回答"
    r.delete(key1)

    # 2) 降级结果不缓存：LLM 恢复后同问题应重新调用并拿到真实回答
    class FlakyLLM:
        def __init__(self):
            self.calls = 0
            self.fail = True

        def chat(self, *a, **k):
            self.calls += 1
            if self.fail:
                self.fail = False
                raise TimeoutError("第一次超时")
            return "恢复后的回答"

    flaky = FlakyLLM()
    q2 = f"降级不缓存测试-{uuid4().hex[:8]}"
    key2 = knowledge_qa._key(q2, None, None, None)
    with patch.object(fmod, "get_llm_client", return_value=flaky), patch.object(
        knowledge_qa, "retrieve_docs", return_value=docs
    ):
        r3 = knowledge_qa.answer(q2)
        r4 = knowledge_qa.answer(q2)
    assert "片段A" in r3.answer, "第一次应降级返回检索结果"
    assert r4.answer == "恢复后的回答", "降级结果不应被缓存，第二次应重新调用 LLM"
    assert flaky.calls == 2, f"降级不缓存 => 两次都应调用 LLM，实际 {flaky.calls} 次"
    r.delete(key2)

    print("[cache] 命中缓存不消耗 token + 降级结果不缓存 OK")


def test_endpoint_no_500() -> None:
    from unittest.mock import patch
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import knowledge_qa
    from app.utils import circuit_breaker as cb
    from app.utils import fallback as fmod

    cb.get_circuit_breaker().reset()

    class TimeoutLLM:
        def chat(self, *a, **k):
            raise TimeoutError("模拟超时")

    docs = [{"document": "片段A", "id": "1", "score": 0.9, "source": "vector", "metadata": {}}]
    q = f"接口降级测试-{uuid4().hex[:8]}"

    with patch.object(fmod, "get_llm_client", return_value=TimeoutLLM()), patch.object(
        knowledge_qa, "retrieve_docs", return_value=docs
    ):
        with TestClient(app) as client:
            resp = client.post("/api/ai/knowledge-qa", json={"query": q})

    assert resp.status_code == 200, f"降级应返回 200 而非 500：{resp.text}"
    data = resp.json()["data"]
    assert "片段A" in data["answer"], "降级应返回检索结果作为可用答案"
    print("[endpoint] LLM 超时降级返回 200 + 检索结果（不抛 500）OK")


if __name__ == "__main__":
    test_build_key()
    test_build_key_config_sensitive()
    test_fallback()
    test_fallback_trace_stage()
    test_deserialize_tolerant()
    test_cache_integration()
    test_endpoint_no_500()
    print("\n[全部通过] 第 7 轮验证完成")
