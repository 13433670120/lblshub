"""基础日志配置。

提供统一的日志初始化，让业务模块用 ``logging.getLogger(__name__)`` 拿到带统一格式的 logger。
第 6 轮在此基础上叠加 ``app.trace`` 专用 logger：以一行一 JSON 输出 traceId 结构化日志。
"""
from __future__ import annotations

import logging

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


class _JsonOnlyFormatter(logging.Formatter):
    """trace 专用 formatter：只输出 message 本身（message 已是 JSON 字符串）。

    与普通应用日志的 ``时间 | 级别 | logger | 消息`` 格式分开，避免前缀污染 JSON，
    让阶段四 / 运维能按行 ``json.loads`` 直接解析、按 trace_id 聚合。
    """

    def format(self, record: logging.LogRecord) -> str:
        return record.getMessage()


def setup_logging(level: str = "INFO") -> None:
    """初始化根日志器与 trace 日志器（幂等：已存在 handler 时不重复叠加）。"""
    # `root.handlers` 是根 logger 挂载的处理器列表
    # 如果根 logger 还没有任何 handler，才新建 handler
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(handler)
    # `getattr(logging, xxx, logging.INFO)`：从 logging 模块取对应的级别常量；取不到就默认 INFO
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # trace 结构化日志：独立 logger，纯 JSON 行输出，不 propagate 到根（避免被普通格式再打一遍）
    trace = logging.getLogger("app.trace")
    trace.propagate = False
    if not trace.handlers:
        trace_handler = logging.StreamHandler()
        trace_handler.setFormatter(_JsonOnlyFormatter())
        trace.addHandler(trace_handler)
    trace.setLevel(logging.INFO)

    # 静默第三方库的 INFO 日志（httpx/openai 请求日志较嘈杂），仅保留业务日志
    for noisy in ("httpx", "httpcore", "openai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
