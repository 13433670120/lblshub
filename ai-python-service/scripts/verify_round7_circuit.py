"""LLM 熔断验证脚本（第 7 轮工程治理 - 稳定性增强）。

覆盖（全部秒级、不调用真实 LLM / 本地模型）：
  1. CircuitBreaker 三态状态机：closed -> open -> half-open -> closed 完整流转
  2. try_llm 集成：连续失败 N 次后熔断打开，后续请求短路跳过 LLM（不再调 LLM）

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round7_circuit.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_circuit_breaker_state_machine() -> None:
    """纯单元测试：三态流转 + 冷却 + 半开探测。"""
    from app.utils import circuit_breaker as cb

    clock = {"t": 0.0}

    def fake_monotonic() -> float:
        return clock["t"]

    breaker = cb.CircuitBreaker()
    with patch.object(cb.time, "monotonic", side_effect=fake_monotonic):
        # 初始 closed：放行
        assert breaker.state == cb.CLOSED
        assert breaker.allow() is True

        # 连续失败达到阈值 -> open
        from app.config import get_settings
        threshold = get_settings().circuit.failure_threshold
        for _ in range(threshold):
            breaker.record_failure()
        assert breaker.state == cb.OPEN

        # open 冷却未到 -> 拒绝（短路）
        assert breaker.allow() is False

        # 冷却到期 -> half-open，放一个探测
        clock["t"] += get_settings().circuit.cooldown_seconds + 1
        assert breaker.allow() is True
        assert breaker.state == cb.HALF_OPEN

        # 探测在飞 -> 其他请求拒绝
        assert breaker.allow() is False

        # 探测成功 -> closed
        breaker.record_success()
        assert breaker.state == cb.CLOSED

        # 再次连续失败 -> open；冷却后探测失败 -> 重新 open
        for _ in range(threshold):
            breaker.record_failure()
        assert breaker.state == cb.OPEN
        clock["t"] += get_settings().circuit.cooldown_seconds + 1
        assert breaker.allow() is True  # 半开探测
        breaker.record_failure()        # 探测失败
        assert breaker.state == cb.OPEN

    print("[circuit] 三态状态机（closed/open/half-open + 冷却 + 探测）OK")


def test_try_llm_circuit_short_circuit() -> None:
    """集成测试：连续失败 N 次后，后续请求被熔断短路，不再调 LLM。"""
    from app.config import get_settings
    from app.utils import circuit_breaker as cb
    from app.utils import fallback as fmod

    class AlwaysFailLLM:
        def __init__(self):
            self.calls = 0

        def chat(self, *a, **k):
            self.calls += 1
            raise TimeoutError("模拟超时")

    fake = AlwaysFailLLM()
    # 重置熔断器到 closed（模块级单例，测试前确保干净）
    breaker = cb.get_circuit_breaker()
    breaker.record_success()

    threshold = get_settings().circuit.failure_threshold
    with patch.object(fmod, "get_llm_client", return_value=fake):
        # 前 threshold 次：真实调用 LLM 并失败
        for _ in range(threshold):
            text, exc = fmod.try_llm([{"role": "user", "content": "x"}])
            assert text is None and isinstance(exc, TimeoutError)
        assert fake.calls == threshold

        # 第 threshold+1 次：熔断打开，短路跳过 LLM，返回 (None, None)
        text, exc = fmod.try_llm([{"role": "user", "content": "x"}])
        assert text is None and exc is None, "熔断短路应返回 (None, None)"
        assert fake.calls == threshold, f"熔断打开后应跳过 LLM，实际调用 {fake.calls} 次"

    print(f"[circuit] try_llm 连续失败 {threshold} 次后短路跳过 LLM OK")


def test_error_classification() -> None:
    """错误分级：永久错误降级 + 告警 + 不熔断；临时错误降级 + 熔断。"""
    from app.config import get_settings
    from app.utils import circuit_breaker as cb
    from app.utils import fallback as fmod
    from app.utils import tracing

    class PermanentError(Exception):
        pass

    class TransientError(Exception):
        pass

    breaker = cb.get_circuit_breaker()
    threshold = get_settings().circuit.failure_threshold

    # 1) 永久错误（认证/权限）：连续失败 threshold+2 次也不熔断，且 trace 带 alert 标记
    breaker.reset()

    class AuthFailLLM:
        def chat(self, *a, **k):
            raise PermanentError("401 key 失效")

    tracing.new_trace(chat_type="log_generate")
    with patch.object(fmod, "_AUTH_ERRORS", (PermanentError,)), patch.object(
        fmod, "get_llm_client", return_value=AuthFailLLM()
    ):
        for _ in range(threshold + 2):
            text, exc = fmod.try_llm([{"role": "user", "content": "x"}])
            assert text is None and isinstance(exc, PermanentError)
    assert breaker.state == cb.CLOSED, f"永久错误不应触发熔断，实际 {breaker.state}"
    fallback_stages = [s for s in tracing.get_trace().stages if s.name == "fallback"]
    assert any(s.meta.get("alert") == "auth" for s in fallback_stages), "永久错误 trace 应带 alert=auth"

    # 2) 临时错误（超时/连接）：连续失败 threshold 次触发熔断
    breaker.reset()

    class TimeoutLLM:
        def __init__(self):
            self.calls = 0

        def chat(self, *a, **k):
            self.calls += 1
            raise TransientError("timeout")

    with patch.object(fmod, "get_llm_client", return_value=TimeoutLLM()):
        for _ in range(threshold):
            fmod.try_llm([{"role": "user", "content": "x"}])
    assert breaker.state == cb.OPEN, "临时错误连续失败应触发熔断"

    print("[circuit] 错误分级：永久错误不熔断 + alert 标记、临时错误熔断 OK")


if __name__ == "__main__":
    test_circuit_breaker_state_machine()
    test_try_llm_circuit_short_circuit()
    test_error_classification()
    print("\n[全部通过] 第 7 轮熔断验证完成")
