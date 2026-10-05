"""RRF（Reciprocal Rank Fusion）融合（自实现，不依赖库）。

职责：把多路召回（向量 + BM25）的排序结果按「倒数排名」融合成单一排序。
向量路擅长语义相似，BM25 路擅长关键词命中，RRF 让两边都排在前面的文档
获得更高综合分，取长补短，是混合检索的融合层。

公式：
    score(doc) = Σ_i  w_i / (k + rank_i(doc))

    - w_i：第 i 路权重（配置 bm25_weight / vector_weight）
    - k：平滑常数（配置 rrf_k，默认 60），避免排名第 1 的分数被过度放大
    - rank_i(doc)：doc 在第 i 路结果中的排名（从 1 起）

设计要点：

- 融合 key 用文档 ``id``（向量库与 BM25 索引共享同一套 id），天然对齐。
- 同时保留各路来源（``source`` 字段），方便第 5 轮评估与第 6 轮可观测追溯召回来源。

用法：
    from app.retrieval.fusion import rrf_fuse

    fused = rrf_fuse([vector_hits, bm25_hits], k=60, weights=[0.5, 0.5])
"""
from __future__ import annotations


def rrf_fuse(
    ranked_lists: list[list[dict]],
    k: int = 60,
    weights: list[float] | None = None,
) -> list[dict]:
    """融合多路排序结果，返回按 RRF 综合分降序的文档列表。

    参数：
        ranked_lists: 多路召回结果，每路为 [{id, document, metadata, score, source?}, ...]
            列表内部需已按相关度降序（排名越靠前越好）。
        k: RRF 平滑常数（默认 60）。
        weights: 各路权重，与 ranked_lists 等长；None 表示各路等权 1.0。

    返回：融合后的文档列表，score 为 RRF 综合分，source 为多路来源拼接（如 "bm25+vector"）。
    """
    if not ranked_lists:
        return []
    if weights is None:
        weights = [1.0] * len(ranked_lists)

    scores: dict[str, float] = {}
    payload: dict[str, dict] = {}
    sources: dict[str, set[str]] = {}

    for lst, w in zip(ranked_lists, weights):
        for rank, item in enumerate(lst, start=1):
            doc_id = item["id"]
            scores[doc_id] = scores.get(doc_id, 0.0) + w / (k + rank)
            # 只保留第一次出现的 payload（各路的 document/metadata 一致，取任意一路即可）
            if doc_id not in payload:
                payload[doc_id] = item
            src = item.get("source") or "unknown"
            sources.setdefault(doc_id, set()).add(src)

    fused = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

    result: list[dict] = []
    for doc_id, score in fused:
        doc = dict(payload[doc_id])
        doc["score"] = round(score, 6)
        doc["source"] = "+".join(sorted(sources.get(doc_id, {"unknown"})))
        result.append(doc)
    return result
