"""阶段四第 2 轮 B 验证脚本：日志入库 / 删除闭环（直接驱动 service 层，不经 HTTP）。

验证点：
1. ingest_log 写入日志库，分块 id 符合 ``log-{id}-t{k}-chunk{j}``，多标签按标签冗余。
2. 幂等：重复入库先删旧块再写，不产生脏数据。
3. delete_by_source 按 source_id 精确清理。

用独立测试 log_id=999999，不污染真实业务数据；末尾清理干净。

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round4b_log_ingest.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.retrieval.vector_store import get_vector_store
from app.services.ingest import SOURCE_ID, delete_by_source, ingest_log

LOG_ID = 999999


def main() -> None:
    store = get_vector_store()
    # 清理可能的历史残留（幂等）
    store.delete(where={SOURCE_ID: LOG_ID})

    # 1. 入库（多标签冗余：java + 测试，各一份 chunk）
    n = ingest_log(
        log_id=LOG_ID,
        title="测试日志：Stream 学习",
        content="今天学习了 Java 的 Stream 流操作，重点掌握了 map / filter / collect 的用法。",
        log_type="学习",
        tags=["java", "测试"],
        timestamp=1750000000,
    )
    print(f"[1] ingest_log chunk_count={n}")
    assert n > 0, "入库分块数应大于 0"

    docs = store.get_all(where={SOURCE_ID: LOG_ID})
    print(f"[2] 写入后分块数={len(docs)}")
    for d in docs:
        print(f"    id={d['id']} tag={d['metadata'].get('tag')} type={d['metadata'].get('log_type')}")
    tags_seen = {d["metadata"].get("tag") for d in docs}
    assert tags_seen == {"java", "测试"}, f"多标签冗余错误: {tags_seen}"

    # 3. 幂等：重复入库（改内容、减标签）后应无旧块残留
    n2 = ingest_log(
        log_id=LOG_ID,
        title="测试日志：Stream 学习（改）",
        content="今天学习了 Java 的 Stream 流操作。",
        log_type="学习",
        tags=["java"],
        timestamp=1750000000,
    )
    docs2 = store.get_all(where={SOURCE_ID: LOG_ID})
    print(f"[3] 二次入库 chunk_count={n2} 实际分块数={len(docs2)}")
    assert n2 == len(docs2), "重复入库后分块数应等于本次写入数（旧块已清）"

    # 4. 删除
    delete_by_source("log", LOG_ID)
    docs3 = store.get_all(where={SOURCE_ID: LOG_ID})
    print(f"[4] 删除后分块数={len(docs3)}")
    assert len(docs3) == 0, "删除后应无残留分块"

    print("VERIFY_OK")


if __name__ == "__main__":
    main()
