"""知识库入库 / 删除服务（阶段四第 2 轮 B / C）。

职责：
- 日志入库：``title + content`` 拼接 -> 分块 -> Embedding -> 写日志库 ``dev_log_knowledge``
  （多标签按标签冗余）-> 刷新日志库 BM25。
- 文档解析入库：读取物理文件（绝对路径）-> 按 file_type（pdf/docx/md/txt）解析文本
  -> 分块 -> Embedding -> 写文档库 ``knowledge_doc`` -> 刷新文档库 BM25。
- 删除：按 ``source_id`` 精确清理对应 collection，并刷新对应 retriever 的 BM25。
- 清空（阶段四第 5 轮）：按 ``source_type`` 清空整个 collection，并刷新对应 retriever 的 BM25，
  供 Java「重建索引」全量重放前清空旧数据。

纯业务函数 + 框架无关，供 routers 层直接调用。重依赖（torch / chromadb / 模型 / pdf / docx 解析库）
延迟导入，避免 app 启动时拉起重依赖（与 summary / knowledge_qa 的约定一致）。
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# source_id 是删除定位字段（非检索过滤字段），入库与删除两侧拼写必须一致（见 stage-4.md 入库设计）。
# 检索过滤字段常量（tag / log_type / timestamp）统一引用 vector_store 的 FIELD_*，避免魔法字符串。
SOURCE_ID = "source_id"


def ingest_log(
    log_id: int,
    title: str,
    content: str,
    log_type: str,
    tags: list[str],
    timestamp: int,
    user_id: int | None = None,
) -> int:
    """把一条日志写入日志库 ``dev_log_knowledge``，返回实际写入的分块数。

    - ``title + content`` 拼接后分块；多标签按标签冗余入库（每个标签一份 chunk），无标签仅一份。
    - 分块 id：``log-{logId}-t{k}-chunk{j}``（k=标签序号、j=分块序号，无标签时 k 恒 0），
      多标签冗余靠 k 区分，避免 ChromaDB ``add`` 对已存在 id 不覆盖导致丢块。
    - 幂等：先 upsert 新块（同 id 覆盖、新 id 新增），再删除「旧 id 中不属于新 id」的残留块；
      embedding / upsert 阶段失败时旧块仍保留，编辑日志重复入库不产生脏数据。
    - 写入后刷新日志库 BM25（待办 #6）。
    """
    from app.core.embedding import get_embedding_client
    from app.retrieval.chunking import get_chunker
    from app.retrieval.retriever import get_retriever
    from app.retrieval.vector_store import (
        FIELD_TAG,
        FIELD_TIMESTAMP,
        FIELD_TYPE,
        FIELD_USER_ID,
        get_vector_store,
    )

    text = "\n".join(part for part in (title, content) if part)
    chunks = get_chunker().split_text(text)

    store = get_vector_store()

    if not chunks:
        # 无内容：删除该日志的全部旧块（幂等）。带 user_id 双重过滤（与 delete_by_source 口径一致）。
        # 多条件必须显式 $and（ChromaDB get/delete 要求每层单操作符）
        cleanup_where = (
            {SOURCE_ID: log_id}
            if user_id is None
            else {"$and": [{SOURCE_ID: log_id}, {FIELD_USER_ID: user_id}]}
        )
        store.delete(where=cleanup_where)
        get_retriever().refresh_bm25()
        return 0

    # 多标签按标签冗余：每个标签一份 chunk；无标签（或过滤后无有效标签）时 tag 置空、仅一份
    clean_tags = [t for t in tags if t] if tags else []
    tag_list = clean_tags or [""]

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict] = []
    for k, tag in enumerate(tag_list):
        for j, chunk in enumerate(chunks):
            ids.append(f"log-{log_id}-t{k}-chunk{j}")
            documents.append(chunk)
            meta = {
                SOURCE_ID: log_id,
                FIELD_TAG: tag,
                FIELD_TYPE: log_type,
                FIELD_TIMESTAMP: timestamp,
            }
            if user_id is not None:
                meta[FIELD_USER_ID] = user_id
            metadatas.append(meta)

    embeddings = get_embedding_client().embed_documents(documents)

    # 先写新块（upsert：同 id 覆盖、新 id 新增）；embedding / upsert 失败时旧块仍保留，
    # 避免「先删后写」在中间步骤失败导致该日志暂时从向量库消失。
    store.upsert(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)

    # 再清理「旧 id 中不属于新 id」的残留块（标签数 / 分块数减少导致的旧块）。
    # 带 user_id 双重过滤（与 delete_by_source 口径一致）；source_id 全局唯一时结果等价，多一层防御。
    new_id_set = set(ids)
    cleanup_where = (
        {SOURCE_ID: log_id}
        if user_id is None
        else {"$and": [{SOURCE_ID: log_id}, {FIELD_USER_ID: user_id}]}
    )
    stale_ids = [d["id"] for d in store.get_all(where=cleanup_where) if d["id"] not in new_id_set]
    if stale_ids:
        store.delete(ids=stale_ids)

    get_retriever().refresh_bm25()
    logger.info("日志 %s 入库完成，写入分块 %d（标签 %s）", log_id, len(ids), tag_list)
    return len(ids)


def _read_text(path: Path) -> str:
    """按常见编码读取纯文本（md / txt），依次尝试 utf-8 / gb18030，失败按 utf-8 容错读取。"""
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(path: Path) -> str:
    """用 pypdf 提取 PDF 文本（每页一段，空页跳过）。"""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()


def _extract_docx(path: Path) -> str:
    """用 python-docx 提取 docx 段落文本。"""
    from docx import Document

    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs).strip()


def _extract_text(file_path: str, file_type: str) -> str:
    """按文件类型解析物理文件为纯文本。

    文件不存在 / 解析失败 / 解析后无内容均抛 ``ValueError``（路由层转 400），不抛 500（待办 #4）。
    """
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise ValueError(f"文件不存在：{file_path}")
    try:
        if file_type == "pdf":
            text = _extract_pdf(path)
        elif file_type == "docx":
            text = _extract_docx(path)
        else:
            text = _read_text(path)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - 解析库异常统一转 ValueError，供上层回写 FAILED
        raise ValueError(f"文件解析失败（{file_type}）：{exc}") from exc

    if not text.strip():
        raise ValueError("文档解析后无内容，无法入库")
    return text


def ingest_file(
    doc_id: int,
    file_path: str,
    file_type: str,
    category: str | None,
    timestamp: int,
    user_id: int | None = None,
) -> int:
    """把一份上传文档写入文档库 ``knowledge_doc``，返回实际写入的分块数。

    - 读取物理文件（绝对路径）-> 按 file_type 解析文本 -> 分块 -> Embedding -> 写文档库。
    - 分块 id：``file-{docId}-chunk{j}``（j 为分块序号，0 起），单文档无标签冗余问题。
    - 幂等：先 upsert 新块（同 id 覆盖、新 id 新增），再删除「旧 id 中不属于新 id」的残留块。
    - 文件不存在 / 解析失败抛 ``ValueError``（调用方转 400），不抛 500（待办 #4）。
    - 写入后刷新文档库 BM25（待办 #6）。
    """
    from app.core.embedding import get_embedding_client
    from app.retrieval.chunking import get_chunker
    from app.retrieval.retriever import get_doc_retriever
    from app.retrieval.vector_store import (
        FIELD_CATEGORY,
        FIELD_TIMESTAMP,
        FIELD_USER_ID,
        get_doc_vector_store,
    )

    text = _extract_text(file_path, file_type)
    chunks = get_chunker().split_text(text)

    store = get_doc_vector_store()

    ids = [f"file-{doc_id}-chunk{j}" for j in range(len(chunks))]
    base_meta = {
        SOURCE_ID: doc_id,
        FIELD_CATEGORY: category or "",
        FIELD_TIMESTAMP: timestamp,
    }
    if user_id is not None:
        base_meta[FIELD_USER_ID] = user_id
    metadatas = [dict(base_meta) for _ in chunks]

    embeddings = get_embedding_client().embed_documents(chunks)

    # 先写新块（upsert：同 id 覆盖、新 id 新增），失败时旧块仍保留
    store.upsert(ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas)

    # 再清理「旧 id 中不属于新 id」的残留块（分块数减少导致的旧块）。
    # 带 user_id 双重过滤（与 delete_by_source 口径一致）；source_id 全局唯一时结果等价，多一层防御。
    new_id_set = set(ids)
    cleanup_where = (
        {SOURCE_ID: doc_id}
        if user_id is None
        else {"$and": [{SOURCE_ID: doc_id}, {FIELD_USER_ID: user_id}]}
    )
    stale_ids = [d["id"] for d in store.get_all(where=cleanup_where) if d["id"] not in new_id_set]
    if stale_ids:
        store.delete(ids=stale_ids)

    get_doc_retriever().refresh_bm25()
    logger.info("文档 %s 入库完成，写入分块 %d", doc_id, len(ids))
    return len(ids)


def delete_by_source(source_type: str, source_id: int, user_id: int | None = None) -> None:
    """按 ``source_id`` 删除对应 collection 的分块，并刷新对应 retriever 的 BM25。

    ``source_type`` ∈ {log, file}：log -> ``dev_log_knowledge``，file -> ``knowledge_doc``。
    ``user_id`` 非空时同时按 userId 过滤（阶段四第 5 轮 userId 隔离，防止越权删他人分块）；
    无匹配块时静默成功（幂等）。
    """
    from app.retrieval.retriever import get_doc_retriever, get_retriever
    from app.retrieval.vector_store import FIELD_USER_ID, get_doc_vector_store, get_vector_store

    # ChromaDB 的 get/delete 要求 where 每层最多一个操作符，多条件必须显式 $and（不能直接给多个顶层 key）
    where = (
        {SOURCE_ID: source_id}
        if user_id is None
        else {"$and": [{SOURCE_ID: source_id}, {FIELD_USER_ID: user_id}]}
    )

    if source_type == "log":
        get_vector_store().delete(where=where)
        get_retriever().refresh_bm25()
    elif source_type == "file":
        get_doc_vector_store().delete(where=where)
        get_doc_retriever().refresh_bm25()
    else:
        raise ValueError(f"未知 source_type: {source_type}")
    logger.info("已删除 %s:%s 的知识库分块（user_id=%s）", source_type, source_id, user_id)


def clear_source_type(source_type: str, user_id: int | None = None) -> int:
    """清空指定知识库分块并刷新 BM25（阶段四第 5 轮重建索引的前置步骤）。

    ``source_type`` ∈ {log, file}：log -> ``dev_log_knowledge``，file -> ``knowledge_doc``。
    真正的「全量重放」由 Java 逐条调 ``ingest-log`` / ``ingest-file`` 完成，
    本函数只负责清空 + 刷新 BM25（待办 #12：文档库与日志库共用同一套重建入口）。

    - ``user_id`` 非空：只清空该用户的分块（userId 隔离，重建只清当前用户）。
    - ``user_id`` 为空：清空整个 collection（旧行为，仅测试 / 无隔离场景）。

    返回清空的分块数；空库返回 0（幂等）。
    """
    from app.retrieval.retriever import get_doc_retriever, get_retriever
    from app.retrieval.vector_store import FIELD_USER_ID, get_doc_vector_store, get_vector_store

    if source_type == "log":
        store = get_vector_store()
        retriever = get_retriever()
    elif source_type == "file":
        store = get_doc_vector_store()
        retriever = get_doc_retriever()
    else:
        raise ValueError(f"未知 source_type: {source_type}")

    if user_id is None:
        deleted = store.count()
        store.reset()
    else:
        where = {FIELD_USER_ID: user_id}
        deleted = store.count(where=where)
        store.delete(where=where)

    retriever.refresh_bm25()
    logger.info("已清空 %s 知识库（user_id=%s），删除分块 %d", source_type, user_id, deleted)
    return deleted
