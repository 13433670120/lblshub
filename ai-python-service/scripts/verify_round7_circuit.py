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


if __name__ == "__main__":
    test_circuit_breaker_state_machine()
    test_try_llm_circuit_short_circuit()
    print("\n[全部通过] 第 7 轮熔断验证完成")
