"""递归固定大小分块（chunk_size / chunk_overlap 走配置）。

职责：把长文档切成固定大小的文本块，供向量化 + BM25 索引统一使用，
是第 3 轮混合检索链路的入口环节。

「递归」语义：优先按粗粒度分隔符（段落换行、单换行、中文句读、空格）切分；
某段仍超长时，退到下一级更细的分隔符继续递归切分，最后退到硬切字符，
保证最终每块都不超过 ``chunk_size``。

设计要点（遵守 stage-3 第 3 轮要求）：

- chunk_size / chunk_overlap 走配置 ``retrieval.chunk_size`` / ``retrieval.chunk_overlap``。
- overlap 用于保留跨块上下文，避免关键句被硬切开（第 5 轮父子分块进阶前的基线做法）。
- 纯手写实现，不依赖 LangChain 的分块器（遵守「核心检索链路保持手写」要求）。

用法：
    from app.retrieval.chunking import get_chunker

    chunker = get_chunker()
    chunks = chunker.split_text("一段很长的开发日志……")
    docs = chunker.split_documents(["日志1", "日志2"])  # -> [{"text":.., "chunk_index":..}]
"""
from __future__ import annotations

from functools import lru_cache

from app.config import get_settings

# 分隔符优先级：从粗粒度到细粒度，最后 "" 表示退到硬切字符
DEFAULT_SEPARATORS = [
    "\n\n",   # 段落
    "\n",     # 单换行
    "。", "！", "？", "；", "，",   # 中文句读
    ".", "!", "?", ";",             # 英文句读
    " ",                            # 空格
    "",                             # 硬切到字符
]


class TextChunker:
    """递归固定大小分块器（参数走配置，惰性读取）。"""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        separators: list[str] | None = None,
    ) -> None:
        cfg = get_settings().retrieval
        self.chunk_size = chunk_size if chunk_size is not None else cfg.chunk_size
        self.chunk_overlap = chunk_overlap if chunk_overlap is not None else cfg.chunk_overlap
        # 允许覆盖分隔符；未传时用默认优先级，并兜底确保 "" 在最后
        seps = list(separators) if separators is not None else list(DEFAULT_SEPARATORS)
        if "" not in seps:
            seps.append("")
        self._separators = seps

        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap({self.chunk_overlap}) 必须小于 chunk_size({self.chunk_size})"
            )

    def split_text(self, text: str) -> list[str]:
        """把单篇文本切成若干块，返回 list[str]。"""
        text = (text or "").strip()
        if not text:
            return []
        return self._split_text(text, self._separators)

    def split_documents(self, texts: list[str]) -> list[dict]:
        """批量分块，返回带 chunk_index 的字典列表（供入库 / 元数据记录用）。

        ``chunk_index`` 为「每篇源文档内」的块序号（从 0 起，每篇重置），
        不是全局唯一标识；全局唯一性由入库层拼 ``id``（源 id + chunk_index）负责。
        """
        chunks: list[dict] = []
        for text in texts:
            pieces = self.split_text(text)
            for j, chunk in enumerate(pieces):
                chunks.append({"text": chunk, "chunk_index": j})
        return chunks

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------
    def _split_text(self, text: str, separators: list[str]) -> list[str]:
        """递归切分：找最粗能切分文本的分隔符，切不动再退更细粒度。"""
        final: list[str] = []

        # 找到第一个（最粗）能真正切分当前文本的分隔符
        separator = ""
        next_separators: list[str] = []
        for i, sep in enumerate(separators):
            if sep == "":
                # 走到硬切字符档
                separator = ""
                next_separators = []
                break
            if sep in text:
                separator = sep
                next_separators = separators[i + 1:]
                break

        # 用选中的分隔符切分；"" 表示逐字符切（最终兜底）
        splits = text.split(separator) if separator else list(text)

        good: list[str] = []   # 已够短的片段，攒着等合并
        for piece in splits:
            if not piece:
                continue
            if len(piece) < self.chunk_size:
                # 先把好的片段存起来，后续可以一起交给_merge_splits合并
                good.append(piece)
            else:
                # piece 仍超长：先合并并收尾之前攒的短片段，再递归处理该超长片段
                if good:
                    final.extend(self._merge_splits(good, separator))
                    good = []
                if not next_separators:
                    # 没有更细的分隔符可用，只能硬切字符
                    final.extend(self._hard_split(piece))
                else:
                    final.extend(self._split_text(piece, next_separators))
        if good:
            final.extend(self._merge_splits(good, separator))
        return final

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        """把一批短片段按 chunk_size 合并成块，并保留 chunk_overlap 重叠。

        注意：重叠是按「片段（piece）」粒度近似实现的——收尾后向前一块末尾回退若干片段，
        实际重叠字符数不一定精确等于 chunk_overlap（受分隔符位置影响）。
        对基线场景足够；若需精确字符级重叠，可在第 5 轮父子分块优化时再精化。
        """
        sep_len = len(separator)
        chunks: list[str] = []
        current: list[str] = []
        total = 0

        for piece in splits:
            piece_len = len(piece)
            # 当前块并入 piece 后累计到的长度（首片段不额外加分隔符）
            would_add = piece_len + (sep_len if current else 0)

            if total + would_add > self.chunk_size and current:
                # 当前块已满，先收尾
                chunk = separator.join(current)
                if chunk:
                    chunks.append(chunk)
                # 弹出前面的片段，为下一块保留 overlap 长度的上下文
                while (
                    total > self.chunk_overlap
                    or (total + would_add > self.chunk_size and total > 0)
                ):
                    popped = current.pop(0)
                    total -= len(popped) + (sep_len if current else 0)

            current.append(piece)
            if total > 0:
                total += sep_len
            total += piece_len

        if current:
            chunk = separator.join(current)
            if chunk:
                chunks.append(chunk)
        return chunks

    def _hard_split(self, text: str) -> list[str]:
        """兜底硬切：按 chunk_size 步进（扣除 overlap）切字符，保证不超长。"""
        chunks: list[str] = []
        start = 0
        step = self.chunk_size - self.chunk_overlap
        while start < len(text):
            chunks.append(text[start:start + self.chunk_size])
            start += step
        return chunks


@lru_cache
def get_chunker() -> TextChunker:
    """返回全局唯一 TextChunker（参数来自配置）。"""
    return TextChunker()
