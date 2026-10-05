"""第 3 轮混合检索链路验证脚本。

覆盖：
  1. 纯逻辑验证（不加载模型）：分块 / 中文分词 / BM25 / RRF 融合
  2. 全链路验证（加载本地 Embedding + Rerank + ChromaDB）：
     写入样例日志 -> 对比「纯向量 / 混合检索 / +重排」命中差异 -> 元数据过滤

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round3.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 样例开发日志（模拟真实日志内容，覆盖不同主题，便于观察召回差异）
SAMPLE_LOGS = [
    {
        "id": "log-java-stream",
        "text": "今天学习了 Java 8 的 Stream 流式编程，掌握了 map、filter、reduce 的用法，用来处理集合数据很方便。",
        "metadata": {"tag": "java", "log_type": "学习", "timestamp": 1750000000},
    },
    {
        "id": "log-npe",
        "text": "修复了登录接口的一个空指针异常 NPE，原因是 user 对象未判空就调用 getName 方法，加了一个判空兜底。",
        "metadata": {"tag": "java", "log_type": "问题", "timestamp": 1750100000},
    },
    {
        "id": "log-vue3",
        "text": "前端使用 Vue3 组合式 API 重构了列表页，用 props 和 emit 实现父子组件通信，代码更清晰了。",
        "metadata": {"tag": "vue", "log_type": "开发", "timestamp": 1750200000},
    },
    {
        "id": "log-slow-query",
        "text": "定位到数据库慢查询问题，给 user 表的 name 字段加了索引，查询时间从 3 秒降到 50 毫秒。",
        "metadata": {"tag": "数据库", "log_type": "问题", "timestamp": 1750300000},
    },
    {
        "id": "log-docker",
        "text": "把后端服务打成 Docker 镜像，用 docker-compose 编排了 PostgreSQL 和 Redis，实现一键启动。",
        "metadata": {"tag": "部署", "log_type": "开发", "timestamp": 1750400000},
    },
]


def test_pure_logic() -> None:
    """不加载模型，快速验证分块 / 分词 / BM25 / RRF。"""
    from app.retrieval.bm25 import BM25Index, tokenize
    from app.retrieval.chunking import TextChunker
    from app.retrieval.fusion import rrf_fuse

    # 1. 分块：每块不超过 chunk_size
    chunker = TextChunker(chunk_size=20, chunk_overlap=5)
    text = "今天学习了Java的Stream流式编程。遇到一个NPE问题，排查了很久。最后发现是空指针没有判空导致的。"
    chunks = chunker.split_text(text)
    assert chunks and all(len(c) <= 20 for c in chunks), f"分块超长: {chunks}"
    print(f"[纯逻辑] 分块 OK，chunk_size=20 切成 {len(chunks)} 块：{chunks}")

    # 2. 中文分词（jieba）
    tokens = tokenize("Java Stream 流式编程 空指针")
    print(f"[纯逻辑] 分词 OK：{tokens}")
    assert tokens, "分词结果为空"

    # 3. BM25 关键词检索：命中最相关文档
    docs = [
        {"id": "d1", "document": "Java Stream 流式编程 map filter collect", "metadata": {}},
        {"id": "d2", "document": "修复登录接口的空指针 NPE 异常", "metadata": {}},
        {"id": "d3", "document": "前端 Vue3 组件通信 props emit", "metadata": {}},
    ]
    idx = BM25Index()
    idx.build(docs)
    hits = idx.search("Java Stream 怎么用", top_k=3)
    print(f"[纯逻辑] BM25 检索 OK：{[h['id'] for h in hits]}")
    assert hits[0]["id"] == "d1", "BM25 应把 d1 排第一"

    # 4. RRF 融合：同时出现在两路的文档综合分最高
    vec = [{"id": "d2", "source": "vector"}, {"id": "d1", "source": "vector"}]
    bm = [{"id": "d1", "source": "bm25"}, {"id": "d3", "source": "bm25"}]
    fused = rrf_fuse([vec, bm], k=60, weights=[0.5, 0.5])
    print(f"[纯逻辑] RRF 融合 OK：{[ (x['id'], x['source']) for x in fused ]}")
    assert fused[0]["id"] == "d1", "d1 在两路都靠前，应融合后第一"
    print("[纯逻辑] 全部通过\n")


def _seed_vector_store() -> None:
    """清空并写入样例日志（分块 -> 向量化 -> ChromaDB）。"""
    from app.core.embedding import get_embedding_client
    from app.retrieval.chunking import get_chunker
    from app.retrieval.vector_store import get_vector_store

    store = get_vector_store()
    store.reset()

    embedding = get_embedding_client()
    chunker = get_chunker()

    ids, documents, metadatas = [], [], []
    for log in SAMPLE_LOGS:
        for j, chunk in enumerate(chunker.split_text(log["text"])):
            ids.append(f"{log['id']}-chunk{j}")
            documents.append(chunk)
            metadatas.append({**log["metadata"], "chunk_index": j})
    # 批量向量化（一次编码全部文本），比逐条 embed_query 更省时
    embeddings = embedding.embed_documents(documents)
    store.add(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)
    print(f"[全链路] 已写入 {len(ids)} 个分块到 ChromaDB\n")


def _show_docs(label: str, docs: list[dict]) -> None:
    print(f"  [{label}]")
    if not docs:
        print("    （无结果）")
        return
    for d in docs:
        print(f"    - id={d['id']:<22} source={d.get('source','?'):<16} score={d['score']}")
    print()


def test_retrieval() -> None:
    """加载模型跑全链路，对比三种开关组合的召回差异。"""
    from app.retrieval.retriever import get_retriever

    _seed_vector_store()
    retriever = get_retriever()
    retriever.refresh_bm25()

    # query -> 期望命中的 top1 文档 id（用于断言各开关下目标文档靠前）
    expected_top = {
        "Java Stream 流式编程怎么用": "log-java-stream-chunk0",
        "空指针异常怎么解决": "log-npe-chunk0",
    }

    for q, want in expected_top.items():
        print(f"查询：{q}")
        # 基线：纯向量（关 BM25、关重排）
        vec_only = retriever.retrieve(q, enable_bm25=False, enable_rerank=False)
        _show_docs("纯向量", vec_only)
        # 混合检索：向量 + BM25（关重排）
        hybrid = retriever.retrieve(q, enable_rerank=False)
        _show_docs("混合检索(向量+BM25)", hybrid)
        # 混合 + 重排（全开）
        hybrid_rerank = retriever.retrieve(q)
        _show_docs("混合检索+重排", hybrid_rerank)

        # 断言：三种开关组合下，目标文档都排第一（重排不改变/不劣化正确命中）
        assert vec_only and vec_only[0]["id"] == want, f"纯向量 top1 应为 {want}，实际 {vec_only}"
        assert hybrid and hybrid[0]["id"] == want, f"混合检索 top1 应为 {want}，实际 {hybrid}"
        assert hybrid_rerank and hybrid_rerank[0]["id"] == want, f"重排后 top1 应为 {want}，实际 {hybrid_rerank}"
        print(f"  [断言] 三种配置下 top1 均为 {want} ✅")
        print("=" * 70 + "\n")

    # 元数据过滤：只查 tag=数据库
    print("元数据过滤测试：query='索引 慢查询', tag=['数据库']")
    filtered = retriever.retrieve("索引 慢查询", tags=["数据库"])
    _show_docs("tag=数据库 过滤", filtered)
    assert all(d["metadata"].get("tag") == "数据库" for d in filtered), "过滤未生效"
    print("[全链路] 元数据过滤 OK\n")

    # 时间范围过滤：只查 1750100000 之前
    print("时间范围过滤测试：start_time=1750050000")
    timed = retriever.retrieve("空指针", start_time=1750050000)
    _show_docs("start_time>=1750050000", timed)
    assert all(d["metadata"].get("timestamp", 0) >= 1750050000 for d in timed), "时间过滤未生效"
    print("[全链路] 时间过滤 OK\n")

    # 耗时明细（为第 6 轮可观测预留）
    _docs, timings = retriever.retrieve_with_timings("Java Stream")
    print(f"[全链路] 各环节耗时(ms)：{timings}")
    print("[全链路] 全部通过")


if __name__ == "__main__":
    test_pure_logic()
    test_retrieval()
