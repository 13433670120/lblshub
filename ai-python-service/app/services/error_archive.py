"""报错归档服务（用户确认后写入报错知识库）。

与 code_analysis 分析流程分离：分析只读不写；用户确认分析正确后才调本模块归档，
避免 LLM 误判污染报错库（保证「成长性」积累的是高质量案例）。

归档复用分析阶段已提取的元信息，不额外消耗 LLM。
归并键用 error_type（正则确定性提取），fingerprint 仅作展示描述。
"""
from __future__ import annotations

from app.services._base import extract_exception_type


def resolve_error_type(code: str, error_type: str | None) -> str:
    """归并键 error_type 的兜底：优先传入值，其次正则从 code 提取，再不行「未知错误」。

    保证 error_type 非空，避免 md5('') 把无类型报错全归并到同一文档、污染统计。
    """
    return (error_type or "").strip() or extract_exception_type(code) or "未知错误"


def archive_error(
    code: str,
    error_type: str | None,
    fingerprint: str | None,
    root_cause: str | None,
    solution: str | None,
) -> dict:
    """把一次已确认的报错案例归档进报错库（同 error_type count+1，否则新增）。

    报错库依赖（chromadb / 模型）较重，延迟导入。
    """
    from app.retrieval.error_store import get_error_log_store

    error_type = resolve_error_type(code, error_type)
    fingerprint = (fingerprint or "").strip() or error_type  # fingerprint 仅展示，非空即可
    return get_error_log_store().archive(
        error_type,
        fingerprint,
        root_cause or "",
        solution or "",
        code,
    )


def get_stats() -> list[dict]:
    """按异常类型聚合的高频错误统计（降序）。"""
    from app.retrieval.error_store import get_error_log_store

    return get_error_log_store().stats()
