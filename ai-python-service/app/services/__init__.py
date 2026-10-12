"""各 AI 功能业务逻辑（第 4A 轮）。

5 条链路（纯函数 + 框架无关，供 4B 轮 LangGraph 节点复用）：

- 检索类：knowledge_qa（知识问答）、summary（复盘总结）
- 生成类：log_generate（日志生成）、code_analysis（代码分析）、api_doc（接口文档）

统一通过 ``from app.services import xxx`` 导入具体子模块；本文件不主动 re-export，
避免导入任一链路时被迫拉起全部检索重依赖。
"""
