"""BM25 稀疏关键词检索（rank_bm25 自建内存索引）。

职责：与向量检索互补的第二路召回。向量召回偏「语义相似」，BM25 召回偏「关键词精确命中」，
二者经 RRF 融合取长补短，是第 3 轮混合检索的核心组成。

设计要点（遵守 stage-3 第 3 轮要求）：

- 内存索引：rank_bm25 的 BM25Okapi 在内存里构建 / 打分，文档变更需 rebuild。
- 中文分词：优先 jieba 分词；不可用时回退正则（英文单词 + CJK 双字组），保证无 jieba 也能跑。
- 检索结果形状与向量检索对齐：``{id, document, metadata, score}``，便于 RRF 融合按 id 对齐。

用法：
    from app.retrieval.bm25 import BM25Index, tokenize

    index = BM25Index()
    index.build([{"id": "d1", "document": "今天学了 Java Stream", "metadata": {"tag": "java"}}])
    hits = index.search("Java Stream 怎么用", top_k=3)
"""
from __future__ import annotations

import logging
import re

try:
    import jieba  # type: ignore
    _JIEBA = jieba
except ImportError:  # pragma: no cover - 依赖缺失时的兜底
    _JIEBA = None

try:
    from rank_bm25 import BM25Okapi  # type: ignore
    _HAS_BM25 = True
except ImportError:  # pragma: no cover
    _HAS_BM25 = False

logger = logging.getLogger(__name__)

_CJK_RE = re.compile(r"[一-鿿]+")
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """把文本切成词元序列。

    - 有 jieba：直接 lcut 中文分词（对中文开发日志效果最好）。
    - 无 jieba：回退「英文/数字单词 + 连续中文双字组」，保证功能可用。
    """
    if _JIEBA is not None:
        return [t for t in _JIEBA.lcut(text or "") if t.strip()]

    tokens: list[str] = []
    for m in _WORD_RE.finditer(text or ""):
        tokens.append(m.group().lower())
    for run in _CJK_RE.findall(text or ""):
        if len(run) == 1:
            tokens.append(run)
        else:
            # 中文双字组（bigram）：无分词器时的一种折中切法，覆盖相邻词
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


class BM25Index:
    """内存 BM25 关键词索引。

    文档变更（新增 / 删除 / 修改）后需调用 :meth:`build` 重建，
    由检索链路在懒加载或显式 refresh 时触发。
    """

    def __init__(self) -> None:
        self._docs: list[dict] = []            # [{id, document, metadata}]
        self._corpus: list[list[str]] = []     # 分词后的词元序列（与 _docs 同序）
        self._bm25: BM25Okapi | None = None

    def build(self, docs: list[dict]) -> None:
        """用一批文档构建 BM25 索引。docs 每项需含 id / document（metadata 可选）。"""
        self._docs = [dict(d) for d in docs]
        self._corpus = [tokenize(d.get("document") or "") for d in self._docs]
        # 空语料或 rank_bm25 未安装时不建索引，search 会安全返回 []
        self._bm25 = BM25Okapi(self._corpus) if (self._corpus and _HAS_BM25) else None
        logger.info("BM25 索引已构建，文档数=%d", len(self._docs))

    def search(
        self,
        query: str,
        top_k: int = 10,
        doc_filter=None,
    ) -> list[dict]:
        """关键词检索，返回按 BM25 分数降序的文档列表。

        参数：
            query: 查询文本
            top_k: 返回条数
            doc_filter: 可选，``metadata -> bool`` 的过滤谓词（内存元数据过滤，
                与 ChromaDB 的 where 过滤语义保持一致，供元数据过滤功能复用）

        返回：[{id, document, metadata, score}, ...]，score 为 BM25 原始分（越大越相关）。
        """
        if self._bm25 is None or not self._docs:
            return []
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        # `scores`是一个一维数组，**长度 = 索引中文档总数**
        # `scores[i]` 就是**第 i 篇文档**针对当前 query 的 BM25 相关性分数，分数越高越相关
        # get_scores 返回一个一维数组，长度 = 文档总数，其中 scores[i] 就是第 i 篇文档的 BM25 分数。
        # 这里的顺序，就是 build 时 self._corpus 的顺序，也就是 self._docs 的顺序——三者同序
        scores = self._bm25.get_scores(q_tokens)

        # 打完后按分数降序，过滤 + 截断
        ranked: list[tuple[float, int]] = []
        for i, score in enumerate(scores):
            if doc_filter is not None:
                meta = self._docs[i].get("metadata") or {}
                if not doc_filter(meta):
                    continue
            ranked.append((float(score), i))
        ranked.sort(key=lambda item: item[0], reverse=True)

        return [
            {
                "id": self._docs[i]["id"],
                "document": self._docs[i]["document"],
                "metadata": self._docs[i].get("metadata") or {},
                "score": round(score, 6),
            }
            for score, i in ranked[:top_k]
        ]

    def __len__(self) -> int:
        return len(self._docs)
