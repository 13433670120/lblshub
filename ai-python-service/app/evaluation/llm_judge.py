"""RAGAS 同款生成侧 LLM-as-judge 指标（第 5 轮，自实现）。

用项目已有的 DeepSeek 可插拔客户端做裁判（temperature=0 求稳定），
对「忠实度 / 答案相关性 / 上下文召回」三指标打分 0~1。口径对齐 RAGAS：

- 忠实度 Faithfulness：回答中的每句结论是否都能在【上下文】里找到依据（有没有编造）。
- 答案相关性 Answer Relevance：回答是否切题、是否直接回应了用户问题（有没有跑题）。
- 上下文召回 Context Recall：标准答案的关键信息能否从【上下文】里还原出来（该召回的片段是否到位）。

与 RAGAS 的差别：RAGAS 会先把回答拆成若干命题逐条核验（多轮 LLM 调用），
这里为「最小可用 + 控制成本」用单轮整体打分，rubric 明确到 0~1，仍可复现、可对比。

（为什么不直接 import ragas：ragas 0.4.3 依赖的 langchain-community 0.4.2 已移除
chat_models.vertexai 等 provider 模型，import 即崩，且与项目 langchain 1.4.7 栈冲突，
故按用户决策自实现同款指标，详见 app/evaluation/README.md。）
"""
from __future__ import annotations

import json
import re

from app.core.llm import get_llm_client


def _parse_score(text: str) -> float | None:
    """从 LLM 返回里解析出 0~1 的 score（容错：剥离代码块，取首个 JSON 对象的 score 字段）。"""
    text = (text or "").strip()
    text = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or start >= end:
        return None
    try:
        data = json.loads(text[start:end + 1])
        score = data.get("score")
        if isinstance(score, (int, float)):
            # 越界时夹到 0~1
            return max(0.0, min(1.0, float(score)))
    except Exception:
        return None
    return None


def _judge(system: str, user: str) -> float:
    """统一裁判入口：低温调用 LLM，解析 score，解析失败回退 0（保守：判不达标）。"""
    raw = get_llm_client().chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.0,
    )
    score = _parse_score(raw)
    return score if score is not None else 0.0


def _format_contexts(contexts: list[str]) -> str:
    if not contexts:
        return "（空上下文）"
    return "\n\n".join(f"[{i}] {c}" for i, c in enumerate(contexts, start=1))


_FAITHFULNESS_SYSTEM = """你是严格的评估裁判。判断「回答」是否忠实于「上下文」：
- 回答中的每一条结论，都必须能在上下文中找到明确依据；
- 有依据的越多，分数越高；出现上下文没有的编造信息要扣分。
- 只输出一个 JSON 对象：{"score": 0到1之间的小数, "reason": "一句话说明"}，不要输出其它内容。"""

_FAITHFULNESS_USER = """【上下文】
{context}

【回答】
{answer}"""


def faithfulness(answer: str, contexts: list[str]) -> float:
    """忠实度：回答是否完全基于上下文，无编造。"""
    return _judge(
        _FAITHFULNESS_SYSTEM,
        _FAITHFULNESS_USER.format(context=_format_contexts(contexts), answer=answer or "（空回答）"),
    )


_RELEVANCE_SYSTEM = """你是严格的评估裁判。判断「回答」是否切题、直接回应了「问题」：
- 完全针对问题、没有跑题 = 高分；答非所问或大量无关内容 = 低分。
- 只输出一个 JSON 对象：{"score": 0到1之间的小数, "reason": "一句话说明"}，不要输出其它内容。"""

_RELEVANCE_USER = """【问题】
{question}

【回答】
{answer}"""


def answer_relevance(question: str, answer: str) -> float:
    """答案相关性：回答是否切题。"""
    return _judge(
        _RELEVANCE_SYSTEM,
        _RELEVANCE_USER.format(question=question, answer=answer or "（空回答）"),
    )


_RECALL_SYSTEM = """你是严格的评估裁判。判断「标准答案」中的关键信息能否从「上下文」里还原出来：
- 标准答案的所有要点都能在上下文找到 = 高分；缺失关键要点 = 低分。
- 只输出一个 JSON 对象：{"score": 0到1之间的小数, "reason": "一句话说明"}，不要输出其它内容。"""

_RECALL_USER = """【上下文】
{context}

【标准答案】
{ground_truth}"""


def context_recall(ground_truth: str, contexts: list[str]) -> float:
    """上下文召回：检索到的上下文是否覆盖了标准答案的关键信息。"""
    return _judge(
        _RECALL_SYSTEM,
        _RECALL_USER.format(context=_format_contexts(contexts), ground_truth=ground_truth or "（空）"),
    )
