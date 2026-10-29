# 评估调优闭环（第 5 轮）

本目录实现「可评估、可调优」的检索评估闭环：用离线评测集量化检索命中与生成质量，
以指标对比表为依据做数据驱动调参，不凭感觉（遵守 CLAUDE.md 第 12 条）。

## 目录结构

```
evaluation/
├── dataset/
│   ├── corpus.json     # 检索语料（60 篇项目领域开发日志，可复现）
│   └── eval_set.json   # 评测集（50 题：question + ground_truth + relevant_docs）
├── metrics.py          # 确定性检索指标：HitRate@K / MRR / Recall@K
├── llm_judge.py        # LLM-as-judge 生成指标：忠实度 / 答案相关性 / 上下文召回
├── evaluate.py         # 评估主脚本（灌库 -> 检索对比 -> 生成打分 -> 出报告）
└── README.md           # 本文档
```

## 快速开始

在 `ai-python-service` 目录下、`ai_log311` 环境：

```bash
# 只算检索命中指标（快，不调 LLM，适合快速验证 / 调 RRF 权重）
conda run -n ai_log311 python -m app.evaluation.evaluate --skip-llm

# 完整评估（含 LLM 生成 + 裁判打分，会消耗 DeepSeek API）
conda run -n ai_log311 python -m app.evaluation.evaluate

# 冒烟测试：只跑前 5 题
conda run -n ai_log311 python -m app.evaluation.evaluate --limit 5

# 调参：覆盖 RRF 的 BM25 权重（第 5 轮实测 0.15 最优）
conda run -n ai_log311 python -m app.evaluation.evaluate --skip-llm --bm25-weight 0.15
```

报告默认输出到 `docs/ragas评估报告.md`（Git 管理）。

> 评估检索返回条数固定为 top-5（与生产 `retrieval.top_k` 一致）；要调召回条数 /
> 重排条数 / 分块大小，改 [config.yaml](../config.yaml) 的 `recall_top_n / rerank_top_n / chunk_size`。

## 指标定义

**检索命中指标（确定性，逐配置对比）** —— 主角，证明「纯向量 → +BM25 → +重排」的优化收益：

| 指标 | 含义 |
|------|------|
| HitRate@K | 前 K 条命中至少一个相关文档的题目占比 |
| MRR | 首个相关文档排名倒数的均值 |
| Recall@K | 前 K 条找回的相关文档数 / 相关文档总数 |

三者都基于**文档 id** 判断命中，与检索链路返回的 `score`（纯向量=cosine、
RRF=倒数排名综合分、重排=sigmoid）解耦，因此可跨环节直接比较（符合待办清单 #7）。

**生成侧指标（LLM-as-judge，在「+重排」最优配置上打一次分）**：

| 指标 | 含义 |
|------|------|
| 忠实度 Faithfulness | 回答是否都基于上下文，无编造 |
| 答案相关性 Answer Relevance | 回答是否切题 |
| 上下文召回 Context Recall | 上下文是否覆盖标准答案关键信息 |

## 为什么不用 ragas 库（重要决策）

stage-3 第 5 轮原计划 `requirements.txt 补充: ragas`，但实测 **ragas 0.4.3 与项目
langchain 1.4.7 + langgraph 1.2.17 栈硬冲突**：

- ragas 0.4.3 在 `llms/base.py` 顶部无条件 `from langchain_community.chat_models.vertexai import ChatVertexAI`；
- 它依赖的 `langchain-community 0.4.2` 已把 `vertexai` 等所有 provider 模型拆出，
  该模块只剩 `importlib`，导致 ragas 一 import 就 `ModuleNotFoundError`；
- 要修复只能把 langchain-community 降到 0.3.x → 连带 langchain-core/langchain 降到 0.3.x
  → 破坏阶段 4B 已完成的 LangGraph 意图路由。

经确认，采用 **自实现同款指标**：检索命中指标确定性手写，生成侧指标用项目 DeepSeek
可插拔客户端做 LLM-as-judge（单轮 0~1 打分，rubric 对齐 RAGAS）。收益是不引入脆弱依赖、
保持现有工作环境稳定，且结果可复现、口径可对照。

## 进阶优化（按需，本轮未开启）

stage-3 第 5 轮第 5 项：若基线指标不达标，再开启：

- **查询改写** `retrieval/query_rewrite.py`：LLM 把口语化查询改写成更适合检索的规范化查询。
- **父子分块**：小粒度建索引，命中后返回父级大块，兼顾召回精度与上下文完整性。

开启后需在 `evaluate.py` 的 `CONFIGS` 补一列对比。当前未开启，等基线跑通、确认缺口后再上，
符合「最小可用、迭代开发」原则。
