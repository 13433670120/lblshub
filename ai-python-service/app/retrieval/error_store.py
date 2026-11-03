"""报错归档库封装（code-analysis 检索增强的数据底座）。

独立于知识库 collection（默认 ``code_error_log``），专门存「归一化后的报错案例」。

核心设计：以「异常类型 error_type」为 key 做 upsert 合并——同一类异常（哪怕文件、行号、
变量名、甚至 fingerprint 措辞不同）归并到同一条记录并累加 ``count``，而不是每次新增一条。
这样「高频统计」统计的是「高频错误类型」，而非「高频堆栈文本」，是区别于普通 RAG 的增值点。

文档 id 用 error_type 的 MD5（error_type 由正则确定性提取、措辞不漂移）；fingerprint 仅作
展示描述存 metadata，不参与归并。
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from functools import lru_cache

from app.config import get_settings
from app.core.embedding import get_embedding_client
from app.retrieval.vector_store import VectorStore
from app.utils import tracing

logger = logging.getLogger(__name__)

# 报错案例 metadata 字段名（入库与读取统一引用）
FIELD_ERROR_TYPE = "error_type"
FIELD_FINGERPRINT = "fingerprint"
FIELD_COUNT = "count"
FIELD_TIMESTAMP = "timestamp"
FIELD_ROOT_CAUSE = "root_cause"
FIELD_SOLUTION = "solution"


def _error_type_id(error_type: str) -> str:
    """把异常类型转成稳定的文档 id（MD5），作为归并键。

    归并键用 error_type（正则确定性提取、不漂移），而非 LLM 自由文本 fingerprint，
    保证同类异常稳定归并、count 可靠累加。
    """
    return hashlib.md5((error_type or "未知错误").encode("utf-8")).hexdigest()


class ErrorLogStore:
    """报错案例库：检索历史报错 + 按异常类型归档合并。"""

    def __init__(self) -> None:
        self._store = VectorStore(collection_name=get_settings().error_log.collection_name)
        self._embedding = get_embedding_client()
        # 归档的读-改-写（get_by_id -> count+1 -> upsert）需串行化，避免并发归档丢失计数
        self._lock = threading.Lock()

    def search(self, code: str, top_k: int | None = None) -> list[dict]:
        """向量检索历史报错案例，返回带 metadata(count/error_type/...) 的 [{id, document, metadata, score}]。"""
        n = top_k if top_k is not None else get_settings().error_log.top_k
        # 第 6 轮可观测：记录报错库检索耗时 + 召回条数（无 trace 时静默 no-op）。
        # recall_count 必须在 with 块内写入：span.__exit__ 退出时才快照 meta 到 Stage。
        with tracing.span("error_search") as meta:
            q_vec = self._embedding.embed_query(code)
            hits = self._store.query(q_vec, top_k=n)
            meta["recall_count"] = len(hits)
        return hits

    def archive(
        self,
        error_type: str,
        fingerprint: str,
        root_cause: str,
        solution: str,
        code: str,
    ) -> dict:
        """按异常类型归档：同 error_type count+1，否则新增 count=1。返回归档后摘要。

        文档 id = md5(error_type)，归并键用正则确定性提取的异常类型（而非 LLM 自由文本 fingerprint），
        用 upsert 覆盖已存在记录；读-改-写加锁避免并发 count 丢失。
        """
        doc_id = _error_type_id(error_type)
        doc_text = self._build_document(error_type, fingerprint, root_cause, solution, code)
        # 向量化与 count 无关，放在锁外，避免慢操作（embedding）长时间占用锁
        embeddings = self._embedding.embed_documents([doc_text])

        with self._lock:
            count = 1
            existing = self._store.get_by_id(doc_id)
            if existing:
                old_meta = existing.get("metadata") or {}
                count = int(old_meta.get(FIELD_COUNT, 0)) + 1

            metadata = {
                FIELD_ERROR_TYPE: error_type or "",
                FIELD_FINGERPRINT: fingerprint or "",
                FIELD_COUNT: count,
                FIELD_TIMESTAMP: int(time.time()),
                FIELD_ROOT_CAUSE: root_cause or "",
                FIELD_SOLUTION: solution or "",
            }
            self._store.upsert(
                ids=[doc_id],
                documents=[doc_text],
                embeddings=embeddings,
                metadatas=[metadata],
            )

        logger.info("报错归档 error_type=%r count=%d", error_type, count)
        return {
            "fingerprint": fingerprint,
            "error_type": error_type,
            "count": count,
            "root_cause": root_cause,
            "solution": solution,
        }

    def stats(self) -> list[dict]:
        """按异常类型聚合出现次数，返回高频错误统计（降序）。"""
        agg: dict[str, int] = {}
        for d in self._store.get_all():
            meta = d.get("metadata") or {}
            error_type = meta.get(FIELD_ERROR_TYPE) or "未知"
            agg[error_type] = agg.get(error_type, 0) + int(meta.get(FIELD_COUNT, 0))
        return sorted(
            [{"error_type": k, "count": v} for k, v in agg.items()],
            key=lambda item: item["count"],
            reverse=True,
        )

    def reset(self) -> None:
        """清空报错库（测试 / 重新灌种子用，生产慎用）。"""
        self._store.reset()

    @staticmethod
    def _build_document(
        error_type: str,
        fingerprint: str,
        root_cause: str,
        solution: str,
        code: str,
    ) -> str:
        """拼接检索正文（向量检索匹配的文本）。"""
        return (
            f"异常类型：{error_type}\n"
            f"错误指纹：{fingerprint}\n"
            f"报错特征：{code}\n"
            f"根因：{root_cause}\n"
            f"解决方案：{solution}"
        )


@lru_cache
def get_error_log_store() -> ErrorLogStore:
    """返回全局唯一 ErrorLogStore（惰性初始化，报错 collection 与模型懒加载）。"""
    return ErrorLogStore()
