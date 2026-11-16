"""LLM 熔断器（三态：closed / open / half-open）。

LLM 连续失败达到阈值后「打开」熔断，直接短路跳过 LLM、走降级（快失败），避免 LLM 整体
故障时每个请求仍白等 ``llm.timeout``（默认 60s）——降级只保证「不 500」，熔断保证「不被
故障拖垮 / 不占满线程池」。

与 ``app/utils/cache.py`` 的 fail-open（Redis 连接失败即短路）对称，补齐
「缓存熔断 + LLM 熔断 + 降级」的稳定性闭环。

状态机（阈值 / 冷却走 config.yaml 的 ``circuit`` 段，热加载生效）：

    closed  --(连续失败 >= failure_threshold)-->  open
    open    --(冷却 >= cooldown_seconds)-------->  half-open（放一个探测）
    half-open --(探测成功)----------------------->  closed
    half-open --(探测失败)----------------------->  open（重置冷却）
    closed  --(任一成功)------------------------>  失败计数清零

线程安全：熔断状态是「跨请求共享」的全局可变状态，用 threading.Lock 保护
（注意：这里不能用 ContextVar——ContextVar 是请求级隔离，而熔断需要全局共享）。
"""
from __future__ import annotations

import logging
import threading
import time

from app.config import get_settings

logger = logging.getLogger(__name__)

# 三态常量
CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitBreaker:
    """线程安全的三态熔断器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._probing = False

    def allow(self) -> bool:
        """是否放行本次 LLM 调用。

        - closed：放行。
        - open：冷却未到则拒绝（短路）；冷却到期转入 half-open 并放行一个探测。
        - half-open：探测在飞则拒绝，否则放行（成为探测）。
        """
        with self._lock:
            if self._state == CLOSED:
                return True
            if self._state == OPEN:
                cfg = get_settings().circuit
                if time.monotonic() - self._opened_at >= cfg.cooldown_seconds:
                    self._state = HALF_OPEN
                    self._probing = True
                    return True
                return False
            # HALF_OPEN：只允许一个探测在飞，其余短路
            if self._probing:
                return False
            self._probing = True
            return True

    def record_success(self) -> None:
        """一次 LLM 调用成功：关闭熔断并清零连续失败计数。"""
        with self._lock:
            self._state = CLOSED
            self._failures = 0
            self._probing = False

    def record_failure(self) -> None:
        """一次 LLM 调用失败：连续失败计数 +1；达到阈值或半开探测失败则打开熔断。"""
        with self._lock:
            cfg = get_settings().circuit
            self._failures += 1
            self._probing = False
            if self._state == HALF_OPEN or self._failures >= cfg.failure_threshold:
                self._state = OPEN
                self._opened_at = time.monotonic()
                logger.warning(
                    "LLM 熔断打开：连续失败 %d 次，冷却 %ss",
                    self._failures, cfg.cooldown_seconds,
                )

    def reset(self) -> None:
        """重置到初始 closed 状态（测试 / 运维手动复位用，生产谨慎）。"""
        with self._lock:
            self._state = CLOSED
            self._failures = 0
            self._opened_at = 0.0
            self._probing = False

    @property
    def state(self) -> str:
        """当前状态（调试 / 测试用）。"""
        with self._lock:
            return self._state


# 模块级单例：熔断状态需跨请求共享，必须全局唯一（在 import 时创建一次，无竞态）。
# 阈值 / 冷却在 allow/record_failure 内现取 get_settings()，故热加载仍生效。
_breaker = CircuitBreaker()


def get_circuit_breaker() -> CircuitBreaker | None:
    """返回全局唯一熔断器；配置 ``circuit.enabled=false`` 时返回 None（调用方跳过熔断）。"""
    if not get_settings().circuit.enabled:
        return None
    return _breaker
