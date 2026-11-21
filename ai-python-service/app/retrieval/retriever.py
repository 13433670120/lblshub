"""混合检索链路组装（第 3 轮核心亮点）。

把 分块 / BM25 / 向量 / RRF 融合 / 重排 / 元数据过滤 串成一条可开关的检索链路，
对外暴露 ``retrieve(query)`` -> 带溯源（source、score）的文档列表。

链路（各环节可独立开关，供第 5 轮评估逐项对比「纯向量 -> +BM25 -> +重排」）：

    1. 向量召回（enable_vector）：query 向量化 -> ChromaDB top-N（含元数据过滤）
    2. BM25 召回（enable_bm25）：内存 BM25 索引 top-N（含元数据过滤）
    3. RRF 融合：双路都开时按权重融合；只开一路时直接取该路
    4. 重排（enable_rerank）：bge-reranker 对粗排候选精排，取 rerank_top_n
    5. 截断返回 top_k

每个环节记录耗时（logging 输出），为第 6 轮 traceId 可观测预留。

设计要点（遵守 stage-3 第 3 轮要求）：

- 双路召回、重排均可独立开关（方法参数 enable_* 可覆盖 config.yaml 开关）。
- 参数（top_k / recall_top_n / rerank_top_n / chunk_size / 融合权重）全部走配置。
- 元数据过滤：tag / 分类（log_type）/ 时间范围，向量路走 ChromaDB where，BM25 路走内存谓词。
- score 语义随开关组合变化：纯向量=cosine 相似度、RRF 融合=倒数排名综合分、
  重排后=cross-encoder sigmoid(0~1)。三者口径不同，第 5 轮评估对比表应按环节单独列分，
  不可跨环节直接比较分值大小。

用法：
    from app.retrieval.retriever import get_retriever

    retriever = get_retriever()
    docs = retriever.retrieve("Java Stream 怎么用", tags=["java"])
    # -> [{"id", "document", "metadata", "score", "source"}, ...]
"""
from __future__ import annotations

import logging
import time
from functools import lru_cache

from app.config import get_settings
from app.core.embedding import get_embedding_client
from app.retrieval.bm25 import BM25Index
from app.retrieval.fusion import rrf_fuse
from app.retrieval.reranker import get_reranker_client
from app.retrieval.vector_store import (
    FIELD_CATEGORY,
    FIELD_TAG,
    FIELD_TIMESTAMP,
    FIELD_TYPE,
    FIELD_USER_ID,
    build_metadata_filter,
    get_doc_vector_store,
    get_vector_store,
)
from app.utils import tracing

logger = logging.getLogger(__name__)


def build_metadata_predicate(
    tags: list[str] | None = None,
    log_type: str | None = None,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    user_id: int | None = None,
):
    """构造 ``metadata -> bool`` 的内存过滤谓词，语义与 ChromaDB where 保持一致。

    用于 BM25 内存索引的元数据过滤（向量路用 ChromaDB where，双路过滤规则统一）。
    """
    def predicate(meta: dict) -> bool:
        if tags and meta.get(FIELD_TAG) not in tags:
            return False
        if log_type and meta.get(FIELD_TYPE) != log_type:
            return False
        if category and meta.get(FIELD_CATEGORY) != category:
            return False
        if user_id is not None and meta.get(FIELD_USER_ID) != user_id:
            return False
        ts = meta.get(FIELD_TIMESTAMP)
        if start_time is not None and (ts is None or ts < start_time):
            return False
        if end_time is not None and (ts is None or ts > end_time):
            return False
        return True

    return predicate


class HybridRetriever:
    """混合检索器：懒加载 BM25 索引，向量 / BM25 / 重排 可开关。"""

    def __init__(self, vector_store=None) -> None:
        # 允许注入独立 VectorStore（第 5 轮评估用独立 collection/目录），缺省用生产知识库单例
        self._vector_store = vector_store or get_vector_store()
        self._embedding = get_embedding_client()
        self._reranker = get_reranker_client()
        self._bm25 = BM25Index()
        self._bm25_built = False

    # ------------------------------------------------------------------
    # 对外 API
    # ------------------------------------------------------------------
    def retrieve(
        self,
        query: str,
        *,
        tags: list[str] | None = None,
        log_type: str | None = None,
        category: str | None = None,
        start_time: int | None = None,
        end_time: int | None = None,
        user_id: int | None = None,
        top_k: int | None = None,
        enable_vector: bool | None = None,
        enable_bm25: bool | None = None,
        enable_rerank: bool | None = None,
        bm25_weight: float | None = None,
        vector_weight: float | None = None,
    ) -> list[dict]:
        """检索主入口，返回带溯源（source、score）的文档列表。

        参数：
            query: 查询文本
            tags / log_type / category / start_time / end_time: 元数据过滤（tag / 分类 / 文档分类 / 时间范围）
            top_k: 最终返回条数；None 表示走 config.yaml 的 retrieval.top_k
            enable_vector / enable_bm25 / enable_rerank: 各环节开关；
                None 表示走 config.yaml 配置，传 True/False 可覆盖（供评估逐项对比）
            bm25_weight / vector_weight: RRF 融合权重覆盖；None 表示走 config.yaml
                （第 5 轮数据驱动调参用：发现等权 BM25 会稀释向量排序时，可调低 BM25 权重）

        返回：[{id, document, metadata, score, source}, ...]，按相关度降序。
        """
        docs, _timings = self._retrieve(
            query,
            tags=tags,
            log_type=log_type,
            category=category,
            start_time=start_time,
            end_time=end_time,
            user_id=user_id,
            top_k=top_k,
            enable_vector=enable_vector,
            enable_bm25=enable_bm25,
            enable_rerank=enable_rerank,
            bm25_weight=bm25_weight,
            vector_weight=vector_weight,
        )
        return docs

    def retrieve_with_timings(
        self,
        query: str,
        *,
        tags: list[str] | None = None,
        log_type: str | None = None,
        category: str | None = None,
        start_time: int | None = None,
        end_time: int | None = None,
        user_id: int | None = None,
        top_k: int | None = None,
        enable_vector: bool | None = None,
        enable_bm25: bool | None = None,
        enable_rerank: bool | None = None,
        bm25_weight: float | None = None,
        vector_weight: float | None = None,
    ) -> tuple[list[dict], dict[str, float]]:
        """同 :meth:`retrieve`，额外返回各环节耗时（毫秒），供第 6 轮可观测复用。"""
        return self._retrieve(
            query,
            tags=tags,
            log_type=log_type,
            category=category,
            start_time=start_time,
            end_time=end_time,
            user_id=user_id,
            top_k=top_k,
            enable_vector=enable_vector,
            enable_bm25=enable_bm25,
            enable_rerank=enable_rerank,
            bm25_weight=bm25_weight,
            vector_weight=vector_weight,
        )

    def refresh_bm25(self) -> None:
        """重建 BM25 索引（向量库文档变更后调用）。"""
        self._bm25_built = False
        self._ensure_bm25()

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------
    def _ensure_bm25(self) -> BM25Index:
        """懒加载：首次使用时把向量库全部文档灌入内存 BM25 索引。"""
        if not self._bm25_built:
            docs = self._vector_store.get_all()
            items = [
                {"id": d["id"], "document": d["document"], "metadata": d["metadata"]}
                for d in docs
            ]
            self._bm25.build(items)
            self._bm25_built = True
        return self._bm25

    def _retrieve(
        self,
        query: str,
        *,
        tags: list[str] | None,
        log_type: str | None,
        category: str | None,
        start_time: int | None,
        end_time: int | None,
        user_id: int | None,
        top_k: int | None,
        enable_vector: bool | None,
        enable_bm25: bool | None,
        enable_rerank: bool | None,
        bm25_weight: float | None,
        vector_weight: float | None,
    ) -> tuple[list[dict], dict[str, float]]:
        cfg = get_settings().retrieval
        timings: dict[str, float] = {}

        use_vector = cfg.enable_vector if enable_vector is None else enable_vector
        use_bm25 = cfg.enable_bm25 if enable_bm25 is None else enable_bm25
        use_rerank = cfg.enable_rerank if enable_rerank is None else enable_rerank
        final_top_k = cfg.top_k if top_k is None else top_k

        # ChromaDB 的 where 过滤（向量路）+ 内存谓词（BM25 路），语义一致
        where = build_metadata_filter(
            tags=tags, log_type=log_type, category=category,
            start_time=start_time, end_time=end_time, user_id=user_id,
        )
        predicate = build_metadata_predicate(
            tags=tags, log_type=log_type, category=category,
            start_time=start_time, end_time=end_time, user_id=user_id,
        )

        ranked_lists: list[list[dict]] = []
        weights: list[float] = []
        # 各路召回结果缓存，供结束时记录召回条数（第 6 轮可观测）
        vector_hits: list[dict] = []
        bm25_hits: list[dict] = []

        # 1. 向量召回
        if use_vector:
            t0 = time.perf_counter()
            q_vec = self._embedding.embed_query(query)
            timings["embed"] = round((time.perf_counter() - t0) * 1000, 2)

            t0 = time.perf_counter()
            vector_hits = self._vector_store.query(q_vec, top_k=cfg.recall_top_n, where=where)
            for hit in vector_hits:
                hit["source"] = "vector"
            timings["vector_recall"] = round((time.perf_counter() - t0) * 1000, 2)

            ranked_lists.append(vector_hits)
            weights.append(cfg.vector_weight if vector_weight is None else vector_weight)

        # 2. BM25 召回
        if use_bm25:
            t0 = time.perf_counter()
            bm25 = self._ensure_bm25()
            bm25_hits = bm25.search(query, top_k=cfg.recall_top_n, doc_filter=predicate)
            for hit in bm25_hits:
                hit["source"] = "bm25"
            timings["bm25_recall"] = round((time.perf_counter() - t0) * 1000, 2)

            ranked_lists.append(bm25_hits)
            weights.append(cfg.bm25_weight if bm25_weight is None else bm25_weight)

        if not ranked_lists:
            logger.info("retrieve 未开启任何召回路（vector=%s, bm25=%s）", use_vector, use_bm25)
            return [], timings

        # 3. 融合 / 取单路
        t0 = time.perf_counter()
        if len(ranked_lists) == 1:
            candidates = ranked_lists[0]
        else:
            candidates = rrf_fuse(ranked_lists, k=cfg.rrf_k, weights=weights)
        timings["fusion"] = round((time.perf_counter() - t0) * 1000, 2)

        # 粗排候选池截断到 recall_top_n（喂给重排器）
        candidates = candidates[:cfg.recall_top_n]

        # 4. 重排
        if use_rerank and candidates:
            t0 = time.perf_counter()
            doc_texts = [c["document"] for c in candidates]
            ranked = self._reranker.rerank(query, doc_texts, top_n=cfg.rerank_top_n)
            # reranker 返回 {index, text, score}，index 是候选池下标，映射回原始候选
            candidates = [
                {**candidates[r["index"]], "score": r["score"]}
                for r in ranked
            ]
            timings["rerank"] = round((time.perf_counter() - t0) * 1000, 2)

        # 5. 最终截断 top_k
        final = candidates[:final_top_k]

        # 第 6 轮可观测：把检索各环节耗时 + 召回条数写入当前 trace（无 trace 时静默 no-op）
        tracing.record_retrieval(
            timings,
            recall_count=len(final),
            vector_hits=len(vector_hits),
            bm25_hits=len(bm25_hits),
        )

        logger.info(
            "retrieve 完成 query=%r 命中=%d 各环节耗时(ms)=%s",
            query, len(final), timings,
        )
        return final, timings


@lru_cache
def get_retriever() -> HybridRetriever:
    """返回全局唯一 HybridRetriever（日志库 dev_log_knowledge，BM25 索引懒加载）。"""
    return HybridRetriever()


@lru_cache
def get_doc_retriever() -> HybridRetriever:
    """返回文档库 HybridRetriever（knowledge_doc collection，BM25 索引懒加载）。

    供知识库问答（knowledge_qa）检索上传的知识文档，与日志库隔离。
    """
    return HybridRetriever(vector_store=get_doc_vector_store())
