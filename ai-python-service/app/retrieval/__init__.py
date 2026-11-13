"""检索链路（第 2~3 轮）。

第 2 轮：vector_store（ChromaDB）、reranker（重排）。
第 3 轮：chunking（分块）、bm25（稀疏检索）、fusion（RRF 融合）、
        retriever（混合检索组装，对外暴露 retrieve）。

设计说明：bm25 / chunking / fusion 为纯逻辑模块（仅依赖 jieba / rank_bm25 / numpy 等轻量库），
在此 eager import；reranker / vector_store / retriever 顶层会 import torch / FlagEmbedding /
chromadb / sentence-transformers 等重依赖，改用 :func:`__getattr__` 延迟导入，
这样「只想用分块 / BM25 / 融合」时不会被强行拉起重模型依赖。
"""
from __future__ import annotations

import importlib

from app.retrieval.bm25 import BM25Index
from app.retrieval.chunking import TextChunker, get_chunker
from app.retrieval.fusion import rrf_fuse

__all__ = [
    "BM25Index",
    "TextChunker",
    "get_chunker",
    "rrf_fuse",
    "get_reranker_client",
    "get_vector_store",
    "get_doc_vector_store",
    "build_metadata_filter",
    "HybridRetriever",
    "get_retriever",
    "get_doc_retriever",
]

# 重依赖模块的 (module, attr) 映射：首次通过 `from app.retrieval import X` 访问时才真正加载
_HEAVY_IMPORTS = {
    "get_reranker_client": ("app.retrieval.reranker", "get_reranker_client"),
    "get_vector_store": ("app.retrieval.vector_store", "get_vector_store"),
    "get_doc_vector_store": ("app.retrieval.vector_store", "get_doc_vector_store"),
    "build_metadata_filter": ("app.retrieval.vector_store", "build_metadata_filter"),
    "HybridRetriever": ("app.retrieval.retriever", "HybridRetriever"),
    "get_retriever": ("app.retrieval.retriever", "get_retriever"),
    "get_doc_retriever": ("app.retrieval.retriever", "get_doc_retriever"),
}


def __getattr__(name: str):
    """延迟导入重依赖子模块（PEP 562 模块级 __getattr__）。"""
    if name in _HEAVY_IMPORTS:
        module_name, attr = _HEAVY_IMPORTS[name]
        module = importlib.import_module(module_name)
        return getattr(module, attr)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
