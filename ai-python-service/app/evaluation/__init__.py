"""评估调优闭环（第 5 轮）。

离线评测集 + 检索命中指标（HitRate@K / MRR / Recall@K）+ LLM-as-judge 生成指标
（忠实度 / 答案相关性 / 上下文召回）。因 ragas 库与项目 langchain 1.4.7 栈冲突，
此处自实现 RAGAS 同款指标（不引入 ragas），详见本包 README.md。
"""
