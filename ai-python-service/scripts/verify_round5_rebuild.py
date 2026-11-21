"""阶段四第 5 轮验证脚本：清空知识库（重建索引前置）服务层逻辑。

验证点（用 fake 打桩 store/retriever，不 import 重检索依赖、不触碰真实 ChromaDB 生产库）：
1. clear_source_type("log") 清空日志库：返回清空前 count，并调用 log store.reset + log retriever.refresh_bm25。
2. clear_source_type("file") 清空文档库：返回清空前 count，并调用 file store.reset + file retriever.refresh_bm25。
3. 未知 source_type 抛 ValueError。

真正的全量重放由阶段四 Java 逐条 ingest-log / ingest-file 完成，本脚本只验证 Python 侧「清空」语义。

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/verify_round5_rebuild.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ingest import clear_source_type  # noqa: E402


class FakeStore:
    """记录 reset 调用、返回固定 count 的假 store。"""

    def __init__(self, count: int) -> None:
        self._count = count
        self.reset_called = False

    def count(self) -> int:
        return self._count

    def reset(self) -> None:
        self.reset_called = True


class FakeRetriever:
    """记录 refresh_bm25 调用的假 retriever。"""

    def __init__(self) -> None:
        self.refresh_called = False

    def refresh_bm25(self) -> None:
        self.refresh_called = True


def test_clear_source_type() -> None:
    log_store = FakeStore(count=7)
    file_store = FakeStore(count=3)
    log_retriever = FakeRetriever()
    file_retriever = FakeRetriever()

    # clear_source_type 内部是延迟 import，故 patch 模块属性而非参数
    with mock.patch("app.retrieval.vector_store.get_vector_store", return_value=log_store), \
         mock.patch("app.retrieval.vector_store.get_doc_vector_store", return_value=file_store), \
         mock.patch("app.retrieval.retriever.get_retriever", return_value=log_retriever), \
         mock.patch("app.retrieval.retriever.get_doc_retriever", return_value=file_retriever):

        # 1. 日志库清空
        deleted = clear_source_type("log")
        assert deleted == 7, f"日志库清空应返回清空前 count=7，实际={deleted}"
        assert log_store.reset_called, "日志库应调用 store.reset"
        assert log_retriever.refresh_called, "日志库应调用 retriever.refresh_bm25"
        assert not file_store.reset_called, "清空日志库不应误清文档库"
        print(f"[1] clear_source_type('log') 返回 deleted_count={deleted}，reset/refresh_bm25 均触发 OK")

        # 2. 文档库清空
        deleted = clear_source_type("file")
        assert deleted == 3, f"文档库清空应返回清空前 count=3，实际={deleted}"
        assert file_store.reset_called, "文档库应调用 store.reset"
        assert file_retriever.refresh_called, "文档库应调用 retriever.refresh_bm25"
        print(f"[2] clear_source_type('file') 返回 deleted_count={deleted}，reset/refresh_bm25 均触发 OK")

        # 3. 未知 source_type 抛 ValueError
        try:
            clear_source_type("unknown")
        except ValueError as exc:
            print(f"[3] clear_source_type('unknown') 正确抛出 ValueError: {exc}")
        else:
            raise AssertionError("未知 source_type 应抛 ValueError")

    print("VERIFY_OK")


if __name__ == "__main__":
    test_clear_source_type()
    print("\n[全部通过] 阶段四第 5 轮清空知识库服务层验证完成")
