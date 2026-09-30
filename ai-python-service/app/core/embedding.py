"""本地 Embedding 模型封装（BAAI/bge-m3，sentence-transformers）。

职责：为向量检索提供文本向量化能力，统一对外暴露 ``embed_documents`` / ``embed_query``。

设计要点（遵守 stage-3 第 2 轮要求）：

- 懒加载 + 单例：服务启动不加载模型，首次调用才加载，避免启动阻塞与重复加载。
- 按 fp16/bf16 精度加载到 CUDA（本机 RTX 5060 8G，两模型 fp16 合计约 2G 显存）。
- 模型路径走配置 ``models.embedding_model_path``（本地已下载，不联网重复下载）。
- bge-m3 查询侧无需 instruction 前缀，直接编码即可（区别于老版 bge 需加「为这个句子生成表示…」）。

用法：
    from app.core.embedding import get_embedding_client

    emb = get_embedding_client()
    vecs = emb.embed_documents(["今天学习了 Java 的 Stream 流", "修复了登录接口的 NPE 问题"])
    q_vec = emb.embed_query("Java Stream 怎么用")
"""
from __future__ import annotations

import logging
from functools import lru_cache

import torch
from sentence_transformers import SentenceTransformer

from app.config import get_settings

logger = logging.getLogger(__name__)


def _resolve_device(device: str) -> str:
    """把配置的设备名解析为实际可用设备（cuda 不可用时回退 cpu）。"""
    if device == "cuda" and not torch.cuda.is_available():
        logger.warning("配置 device=cuda 但本机 CUDA 不可用，回退 cpu")
        return "cpu"
    return device


def _resolve_dtype(dtype: str) -> torch.dtype:
    """把配置的精度字符串映射为 torch.dtype（fp16 / bf16 / 其他回退 fp32）。"""
    if dtype == "fp16":
        return torch.float16
    if dtype == "bf16":
        return torch.bfloat16
    logger.warning("未知 dtype 配置 %r，回退 fp32", dtype)
    return torch.float32


class EmbeddingClient:
    """bge-m3 向量化客户端（懒加载 + 单例）。"""

    def __init__(self) -> None:
        cfg = get_settings().models
        self._model_path = cfg.embedding_model_path
        self._device = _resolve_device(cfg.device)
        self._dtype = _resolve_dtype(cfg.dtype)
        self._model: SentenceTransformer | None = None

    def _ensure_loaded(self) -> SentenceTransformer:
        """首次调用时加载模型（懒加载），后续复用同一实例。"""
        if self._model is None:
            logger.info(
                "加载 Embedding 模型 %s（device=%s, dtype=%s）",
                self._model_path, self._device, self._dtype,
            )
            # model_kwargs 透传给 transformers.from_pretrained，直接以 fp16/bf16 加载权重，
            # 既降低显存也减少加载时的内存峰值
            self._model = SentenceTransformer(
                self._model_path,
                device=self._device,
                model_kwargs={"torch_dtype": self._dtype},
            )
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量向量化文档（写入 ChromaDB 用），返回 list[list[float]]，维度 1024。"""
        if not texts:
            return []
        model = self._ensure_loaded()
        embeddings = model.encode(
            texts,
            normalize_embeddings=True,   # 归一化，配合 ChromaDB 的 cosine 空间
            show_progress_bar=False,
        )
        return embeddings.tolist()

    def embed_query(self, text: str) -> list[float]:
        """向量化单条查询（向量检索用），返回 list[float]。"""
        model = self._ensure_loaded()
        embedding = model.encode(
            [text],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return embedding[0].tolist()

    @property
    def dimension(self) -> int:
        """返回向量维度（bge-m3 稠密向量为 1024），供校验 / ChromaDB 建集合参考。"""
        model = self._ensure_loaded()
        return model.get_embedding_dimension()


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    """返回全局唯一 EmbeddingClient（惰性初始化，避免重复加载模型）。"""
    return EmbeddingClient()
