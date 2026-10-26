"""LangGraph 编排、意图路由、5 条功能链路（第 4B 轮）。

- ``router``：LLM 意图分类（knowledge_qa / summary / log_generate / code_analysis / api_doc）。
- ``graph``：StateGraph 编排统一入口，节点只调用 4A 轮 services 层，不重复业务逻辑。
"""
