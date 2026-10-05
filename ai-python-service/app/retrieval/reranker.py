"""本地 Rerank 模型封装（BAAI/bge-reranker-v2-m3，FlagEmbedding cross-encoder）。

职责：对粗排召回的一批候选文档做精排，按与 query 的相关度重新排序，
供第 3 轮混合检索链路「粗排 top-N → 精排 top-K」使用。

设计要点（遵守 stage-3 第 2 轮要求）：

- 懒加载 + 单例：首次调用才加载模型。
- 按 fp16 / bf16 精度加载到 CUDA，降低显存占用（FlagReranker 原生仅支持 fp16 开关，bf16 走加载后转精度）。
- 模型路径走配置 ``models.reranker_model_path``。
- bge-reranker-v2-m3 推荐开启 normalize（sigmoid 输出，分数稳定在 0~1）。

用法：
    from app.retrieval.reranker import get_reranker_client

    reranker = get_reranker_client()
    ranked = reranker.rerank("Java Stream 怎么用", ["候选文档A", "候选文档B"], top_n=3)
    # -> [{"index": 1, "text": "候选文档B", "score": 0.82}, ...]（按 score 降序）
"""
from __future__ import annotations

import logging
from functools import lru_cache

import torch
from FlagEmbedding import FlagReranker

from app.config import get_settings

logger = logging.getLogger(__name__)


class RerankerClient:
    """bge-reranker-v2-m3 精排客户端（懒加载 + 单例）。"""

    def __init__(self) -> None:
        cfg = get_settings().models
        self._model_path = cfg.reranker_model_path
        self._dtype = cfg.dtype          # 目标精度：fp16 / bf16（其他值按 fp32 处理）
        self._device = cfg.device
        self._model: FlagReranker | None = None

    def _ensure_loaded(self) -> FlagReranker:
        """首次调用时加载模型（懒加载），后续复用同一实例。"""
        if self._model is None:
            device = self._device
            if device == "cuda" and not torch.cuda.is_available():
                logger.warning("配置 device=cuda 但本机 CUDA 不可用，回退 cpu")
                device = "cpu"
            # FlagReranker 仅提供 use_fp16 布尔开关，bf16 需在加载后手动转精度
            use_fp16 = self._dtype == "fp16"
            logger.info(
                "加载 Rerank 模型 %s（device=%s, dtype=%s）",
                self._model_path, device, self._dtype,
            )
            self._model = FlagReranker(
                self._model_path,
                use_fp16=use_fp16,
                devices=device,
            )
            if self._dtype == "bf16":
                # 底层序列分类模型 fp32 加载后原地转 bfloat16，保证与配置语义一致
                self._model.model = self._model.model.to(torch.bfloat16)
        return self._model

    def rerank(self, query: str, docs: list[str], top_n: int | None = None) -> list[dict]:
        """对候选文档按与 query 的相关度重排。

        参数：
            query: 用户问题 / 查询文本
            docs: 候选文档列表（粗排召回结果）
            top_n: 精排后返回的条数；None 表示返回全部（已按分数降序）

        返回：
            [{"index": 文档在输入 docs 中的位置下标, "text": 文档, "score": 相关度 0~1}, ...]，按 score 降序。
            index 只是「传入列表里的位置」，不是知识库文档 id；调用方（如检索链路）据此映射回自己的文档对象。
        """
        if not docs:
            return []
        model = self._ensure_loaded()
        pairs = [(query, doc) for doc in docs]
        # normalize=True：bge-reranker-v2-m3 推荐，sigmoid 归一化后分数更稳定可比
        scores = model.compute_score(pairs, normalize=True)
        # 单 pair 时 compute_score 返回标量，统一转成 list 便于下标取用
        if not isinstance(scores, list):
            scores = [scores]

        ranked = sorted(
            (
                {"index": i, "text": docs[i], "score": round(float(scores[i]), 6)}
                for i in range(len(docs))
            ),
            key=lambda item: item["score"],
            reverse=True,
        )
        return ranked[:top_n] if top_n is not None else ranked


@lru_cache
def get_reranker_client() -> RerankerClient:
    """返回全局唯一 RerankerClient（惰性初始化，避免重复加载模型）。"""
    return RerankerClient()
