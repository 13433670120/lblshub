"""阶段四第 2 轮 C 验证脚本：文档解析入库 / 删除闭环（直接驱动 service 层，不经 HTTP）。

验证点：
1. ingest_file 读取物理文件 -> 解析 -> 写入文档库 knowledge_doc，分块 id 符合 ``file-{id}-chunk{j}``。
2. metadata 写入 source_id / category / timestamp。
3. 幂等：重复入库先删旧块再写，不产生脏数据。
4. 文件不存在抛 ValueError（不抛 500，对应待办 #4）。
5. delete_by_source("file", ...) 按 source_id 精确清理。

用独立测试 doc_id=999999 + 临时 txt 文件，不污染真实业务数据；末尾清理干净。

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round4c_file_ingest.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.retrieval.vector_store import get_doc_vector_store
from app.services.ingest import SOURCE_ID, delete_by_source, ingest_file

DOC_ID = 999999
CONTENT = "SpringBoot 多数据源配置：分别声明 DataSource 与 SqlSessionFactory，用 @MapperScan 指定扫描包。".encode("utf-8")


def main() -> None:
    store = get_doc_vector_store()
    # 清理可能的历史残留（幂等）
    store.delete(where={SOURCE_ID: DOC_ID})

    # 用临时文件承载待解析内容（file_type=txt 走纯文本读取）
    with tempfile.TemporaryDirectory() as tmp:
        file_path = str(Path(tmp) / "sample.md")
        Path(file_path).write_bytes(CONTENT)

        # 1. 入库
        n = ingest_file(
            doc_id=DOC_ID,
            file_path=file_path,
            file_type="md",
            category="测试",
            timestamp=1750000000,
        )
        print(f"[1] ingest_file chunk_count={n}")
        assert n > 0, "入库分块数应大于 0"

        docs = store.get_all(where={SOURCE_ID: DOC_ID})
        print(f"[2] 写入后分块数={len(docs)}")
        for d in docs:
            print(f"    id={d['id']} category={d['metadata'].get('category')} ts={d['metadata'].get('timestamp')}")
        assert all(d["id"].startswith(f"file-{DOC_ID}-chunk") for d in docs), "分块 id 前缀错误"
        assert all(d["metadata"].get("category") == "测试" for d in docs), "category 元数据错误"
        assert all(d["metadata"].get("timestamp") == 1750000000 for d in docs), "timestamp 元数据错误"

        # 2. 幂等：重复入库（改内容）后应无旧块残留
        Path(file_path).write_text("改短一点的内容。", encoding="utf-8")
        n2 = ingest_file(
            doc_id=DOC_ID,
            file_path=file_path,
            file_type="md",
            category="测试",
            timestamp=1750000000,
        )
        docs2 = store.get_all(where={SOURCE_ID: DOC_ID})
        print(f"[3] 二次入库 chunk_count={n2} 实际分块数={len(docs2)}")
        assert n2 == len(docs2), "重复入库后分块数应等于本次写入数（旧块已清）"

        # 3. 文件不存在 -> ValueError（不抛 500）
        try:
            ingest_file(DOC_ID, str(Path(tmp) / "not-exist.md"), "md", "测试", 1750000000)
        except ValueError as exc:
            print(f"[4] 文件不存在正确抛出 ValueError: {exc}")
        else:
            raise AssertionError("文件不存在应抛 ValueError")

    # 4. 删除
    delete_by_source("file", DOC_ID)
    docs3 = store.get_all(where={SOURCE_ID: DOC_ID})
    print(f"[5] 删除后分块数={len(docs3)}")
    assert len(docs3) == 0, "删除后应无残留分块"

    print("VERIFY_OK")


if __name__ == "__main__":
    main()
