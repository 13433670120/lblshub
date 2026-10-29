"""检索评估指标（确定性实现，第 5 轮）。

与 RAGAS 的「检索命中率 / MRR」口径一致，但用文档 id 判断命中，不依赖任何 LLM，
结果可复现、零 API 成本。这些指标是「纯向量 -> +BM25 -> +重排」逐项对比的主角。

指标定义（``retrieved`` 为按相关度降序的文档 id 列表，``relevant`` 为标准相关文档 id 集合）：

- Hit Rate@K：前 K 条里是否至少命中一个相关文档（命中 = 1，未命中 = 0），数据集上取均值。
- MRR（Mean Reciprocal Rank）：首个相关文档排名倒数的均值（第 1 名 = 1，第 2 名 = 0.5，未命中 = 0）。
- Recall@K：前 K 条里命中的相关文档数 / 相关文档总数，衡量「相关文档被找回来多少」。

说明：这里全部基于文档 id 计算，与检索链路返回的 ``score`` 字段（纯向量=cosine、
RRF=倒数排名综合分、重排=sigmoid）解耦，因此跨环节可直接比较，符合待办清单 #7 的要求。
"""
from __future__ import annotations


def hit_rate_at_k(retrieved: list[str], relevant: set[str], k: int) -> bool:
    """前 K 条是否命中至少一个相关文档。"""
    return any(doc_id in relevant for doc_id in retrieved[:k])


def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    """首个相关文档排名倒数（未命中返回 0）。"""
    for rank, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            return 1.0 / rank
    return 0.0


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    """前 K 条命中的相关文档占比（相关文档为空时返回 0，避免除零）。"""
    if not relevant:
        return 0.0
    return sum(1 for doc_id in retrieved[:k] if doc_id in relevant) / len(relevant)


def mean(values: list[float]) -> float:
    """均值（空列表返回 0，避免除零）。"""
    return sum(values) / len(values) if values else 0.0
