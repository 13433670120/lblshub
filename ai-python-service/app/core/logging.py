"""基础日志配置。

本轮只提供统一的日志初始化，让后续模块用 ``logging.getLogger(__name__)``
拿到带统一格式的 logger。第 6 轮会在此基础上叠加 traceId 结构化日志。
"""
from __future__ import annotations

import logging

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def setup_logging(level: str = "INFO") -> None:
    """初始化根日志器（幂等：已存在 handler 时不重复叠加）。"""
    # `root.handlers` 是根 logger 挂载的处理器列表
    # 如果根 logger 还没有任何 handler，才新建 handler
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(handler)
    # `getattr(logging, xxx, logging.INFO)`：从 logging 模块取对应的级别常量；取不到就默认 INFO
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # 静默第三方库的 INFO 日志（httpx/openai 请求日志较嘈杂），仅保留业务日志
    for noisy in ("httpx", "httpcore", "openai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
