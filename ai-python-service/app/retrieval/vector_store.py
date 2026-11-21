"""ChromaDB 向量库封装。

职责：封装 ChromaDB 本地持久化向量库，提供 collection 管理、文档增删、
向量检索（top_k）、元数据过滤（tag / 分类 / 时间），供第 3 轮混合检索复用。

设计要点（遵守 stage-3 第 2 轮要求）：

- 本地持久化路径走配置 ``chroma.persist_dir``（.env 的 CHROMA_DB_PATH 可覆盖）。
- 向量空间用 cosine（bge-m3 向量已归一化，cosine 与内积等价且更直观）。
- 元数据字段约定（供第 3 轮检索 / 第 4 轮知识库入库统一使用）：

    + tag         标签（字符串，单标签；多标签用 $in，见 build_metadata_filter）
    + log_type    分类 / 类型（对应 dev_log.type：学习 / 开发 / 问题，日志库使用）
    + category    文档分类（知识文档库 knowledge_doc 使用）
    + timestamp   时间戳（epoch 秒，int，用于时间范围过滤 $gte / $lte）

用法：
    from app.retrieval.vector_store import get_vector_store

    store = get_vector_store()
    store.add(ids=["d1"], documents=["文本"], embeddings=[[0.1, 0.2, ...]],
              metadatas=[{"tag": "java", "log_type": "开发", "timestamp": 1700000000}])
    hits = store.query([0.1, 0.2, ...], top_k=5, where=build_metadata_filter(tags=["java"]))
"""
from __future__ import annotations

import logging
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings

logger = logging.getLogger(__name__)

# 元数据字段名常量（入库与过滤统一引用，避免魔法字符串）
FIELD_TAG = "tag"
FIELD_TYPE = "log_type"
FIELD_TIMESTAMP = "timestamp"
FIELD_CATEGORY = "category"
FIELD_USER_ID = "user_id"


def build_metadata_filter(
    tags: list[str] | None = None,
    log_type: str | None = None,
    category: str | None = None,
    start_time: int | None = None,
    end_time: int | None = None,
    user_id: int | None = None,
) -> dict | None:
    """构造 ChromaDB ``where`` 过滤条件（tag / 分类 / 文档分类 / 时间范围 / userId）。

    - tags: 多个标签之间为「或」关系（$in）；None 表示不过滤标签。
    - log_type: 精确匹配单个日志分类（学习/开发/问题）。
    - category: 精确匹配单个文档分类（文档库 knowledge_doc 使用）。
    - start_time / end_time: epoch 秒，闭区间 [$gte, $lte]，与 timestamp 字段比较。
    - user_id: 数据归属用户 id（userId 隔离维度）；None 表示不过滤（仅测试/无隔离场景）。

    全部为 None 时返回 None（不过滤）。返回的 dict 可直接传给 VectorStore.query 的 where。
    """
    clauses: list[dict] = []

    # 单个例子：{"tag": "warning"}；多个例子：{"tag": {"$in": ["warning", "error", "info"]}}
    if tags:
        clauses.append({FIELD_TAG: tags[0]} if len(tags) == 1 else {FIELD_TAG: {"$in": list(tags)}})
    if log_type:
        clauses.append({FIELD_TYPE: log_type})
    if category:
        clauses.append({FIELD_CATEGORY: category})
    if user_id is not None:
        clauses.append({FIELD_USER_ID: user_id})

    # 时间范围：$gte / $lte 各为独立的单操作符表达式（ChromaDB 要求每个表达式只能有一个操作符，
    # 不能用 {"timestamp": {"$gte": a, "$lte": b}}，否则报 "exactly one operator"）。
    # 两端都有时，靠末尾的 $and 合并成两个子表达式。
    if start_time is not None:
        clauses.append({FIELD_TIMESTAMP: {"$gte": start_time}})
    if end_time is not None:
        clauses.append({FIELD_TIMESTAMP: {"$lte": end_time}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


class VectorStore:
    """ChromaDB 向量库封装（懒加载客户端 + collection）。"""

    def __init__(
        self,
        collection_name: str | None = None,
        persist_dir: str | None = None,
    ) -> None:
        cfg = get_settings().chroma
        # 允许覆盖持久化目录（第 5 轮评估用独立目录，避免污染生产知识库），缺省走配置
        self._persist_dir = persist_dir or cfg.persist_dir
        # 允许覆盖 collection 名（如独立报错库 code_error_log）；缺省走知识库 collection
        self._collection_name = collection_name or cfg.collection_name
        self._client: chromadb.ClientAPI | None = None
        self._collection = None

    def _ensure_collection(self):
        """惰性创建客户端与 collection（get_or_create，幂等）。"""
        if self._collection is None:
            # anonymized_telemetry=False：关闭 chromadb 遥测，避免启动时联网
            self._client = chromadb.PersistentClient(
                path=self._persist_dir,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                # HNSW 是 ChromaDB 底层的 ANN 索引算法
                metadata={"hnsw:space": "cosine"},
            )
            logger.info(
                "已连接 ChromaDB collection=%s（persist_dir=%s）",
                self._collection_name, self._persist_dir,
            )
        return self._collection

    def add(
        self,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict] | None = None,
    ) -> None:
        """批量写入文档向量（新增）。ids / documents / embeddings 长度需一致。"""
        if not ids:
            return
        self._ensure_collection().add(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def upsert(
        self,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict] | None = None,
    ) -> None:
        """按 id 写入（已存在则覆盖，不存在则新增），供报错库指纹合并 count 使用。

        ChromaDB 的 ``add`` 对已存在 id 不覆盖（保持旧记录），需用 ``upsert`` 才能更新 metadata。
        """
        if not ids:
            return
        self._ensure_collection().upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def delete(self, ids: list[str] | None = None, where: dict | None = None) -> None:
        """按 id 列表或 where 条件删除文档（二者至少提供一个）。"""
        collection = self._ensure_collection()
        if ids:
            collection.delete(ids=ids)
        elif where is not None:
            collection.delete(where=where)

    def query(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        where: dict | None = None,
    ) -> list[dict]:
        """向量检索（支持 top_k 与元数据过滤）。

        返回：[{"id", "document", "metadata", "score"}, ...]
        score 为余弦相似度（= 1 - cosine distance），越高越相关。
        """
        collection = self._ensure_collection()
        n = top_k if top_k is not None else get_settings().retrieval.top_k

        # Chroma 的`collection.query`原生就支持**批量查询**：
        # 一次调用，可以同时传入 N 个不同的查询向量，一次性返回 N 组独立的召回结果
        # 但是目前代码只是利用多查询的格式，来查询单个结果
        # 所以query_embeddings=[query_embedding]
        raw = collection.query(
            query_embeddings=[query_embedding],
            n_results=n,
            where=where,
            # 指定 Chroma 返回哪些附属数据；**默认不会返回 distances/documents，必须显式声明
            include=["documents", "metadatas", "distances"],
        )

        ids = raw.get("ids") or [[]]
        documents = raw.get("documents") or [[]]
        metadatas = raw.get("metadatas") or [[]]
        distances = raw.get("distances") or [[]]

        results: list[dict] = []
        # `enumerate(列表)` 的语义，依次取出列表里的**下标 i**和**列表当前元素**
        for i, doc_id in enumerate(ids[0] if ids else []):
            dist = distances[0][i] if distances and distances[0] else None
            results.append({
                "id": doc_id,
                "document": documents[0][i] if documents and documents[0] else None,
                "metadata": metadatas[0][i] if metadatas and metadatas[0] else {},
                "score": round(1 - dist, 6) if dist is not None else None,
            })
        return results

    def get_all(self, where: dict | None = None) -> list[dict]:
        """返回 collection 内全部文档（id / document / metadata），供 BM25 索引构建。

        参数 where 可选，用于按元数据过滤；None 返回全部。
        返回：[{"id", "document", "metadata"}, ...]
        """
        collection = self._ensure_collection()
        raw = collection.get(where=where, include=["documents", "metadatas"])
        ids = raw.get("ids") or []
        documents = raw.get("documents") or []
        metadatas = raw.get("metadatas") or []
        return [
            {
                "id": ids[i],
                "document": documents[i],
                "metadata": metadatas[i] or {},
            }
            for i in range(len(ids))
        ]

    def get_by_id(self, doc_id: str) -> dict | None:
        """按 id 查单条文档（id / document / metadata），不存在返回 None。

        供报错归档库做「error_type upsert」：先按归并 id 查旧记录，决定 count 累加还是新增。
        """
        collection = self._ensure_collection()
        raw = collection.get(ids=[doc_id], include=["documents", "metadatas"])
        ids = raw.get("ids") or []
        if not ids:
            return None
        return {
            "id": ids[0],
            "document": (raw.get("documents") or [None])[0],
            "metadata": (raw.get("metadatas") or [{}])[0] or {},
        }

    def count(self, where: dict | None = None) -> int:
        """返回 collection 文档数；``where`` 非空时按元数据过滤计数（userId 隔离清空用）。

        Chroma 的 ``count()`` 不支持 where，用 ``get(include=[])`` 只取 id 再数个数，避免加载正文。
        """
        collection = self._ensure_collection()
        if where is None:
            return collection.count()
        return len(collection.get(where=where, include=[])["ids"])

    def reset(self) -> None:
        """清空 collection（仅测试 / 重建索引用，生产慎用）。"""
        collection = self._ensure_collection()
        if collection.count() > 0:
            # 先取全部 id 再删，chromadb 无「清空」语义
            all_ids = collection.get()["ids"]
            if all_ids:
                collection.delete(ids=all_ids)


@lru_cache
def get_vector_store() -> VectorStore:
    """返回全局唯一 VectorStore（惰性初始化客户端与 collection）。"""
    return VectorStore()


@lru_cache
def get_doc_vector_store() -> VectorStore:
    """返回文档库 VectorStore（knowledge_doc collection，惰性初始化）。

    知识库问答（knowledge_qa）检索上传的知识文档，与日志库 dev_log_knowledge 隔离。
    """
    return VectorStore(collection_name=get_settings().chroma.doc_collection_name)
