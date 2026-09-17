# 阶段三：Python AI 微服务开发（企业级检索主线）

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段三开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段二已完成：Java 后端 CRUD 全链路可用（用户鉴权、日志/标签/文档/对话记录 CRUD、文件上传）
- conda 环境 `ai_log311`（Python 3.11）已创建，requirements.txt 就位
- `.env` 已配置 DeepSeek API Key（LLM_API_KEY / LLM_BASE_URL）
- 本地模型 BAAI/bge-m3、BAAI/bge-reranker-v2-m3 已下载（国内可用 HuggingFace 镜像 hf-mirror.com）
- Redis 环境可本地启动或 Docker 启动（第 7 轮用到）

## 阶段三总目标

只操作 ai-python-service 模块，完成企业级检索主线 + 5 条 AI 功能链路 + 评估调优闭环 + 工程治理，全部能力通过 REST 接口对外暴露（供阶段四 Java 侧 WebClient 调用）。

最终输出：一条「可评估、可调优」的检索链路（混合检索 + 重排 + RAGAS 评估），外加生产级工程治理（可观测、缓存、限流降级、配置化）。

## 开发顺序

基础设施 → 检索链路 → LangGraph 意图路由 → RAGAS 评估调优 → 工程治理（可观测+配置化 → 缓存+限流降级）

对应 CLAUDE.md 开发顺序的 2.1 ~ 2.5 五个子步骤：

| 轮次 | 对应 CLAUDE.md | 内容 |
|------|---------------|------|
| 第 1~2 轮 | 2.1 基础设施 | 工程骨架、配置化底座、LLM 可插拔、Embedding/Rerank 本地部署、ChromaDB |
| 第 3 轮 | 2.2 检索链路 | 混合检索 + RRF + 重排 + 查询改写 + 分块 |
| 第 4 轮 | 2.3 意图路由 | LangGraph 编排 5 条功能链路 + SSE 流式 |
| 第 5 轮 | 2.4 评估调优 | RAGAS 评测集 + 指标对比表 |
| 第 6~7 轮 | 2.5 工程治理 | 可观测 + 配置化 → 语义/Redis 缓存 + 限流降级 |

> 约定：每轮完成后提交一次，提交信息见各轮末尾。

---

## 第1轮：工程骨架 + 配置化底座 + LLM 可插拔封装

任务：搭好工程化公共骨架与配置底座，封装可插拔 LLM 客户端，后续各轮在此基础上迭代。只操作 ai-python-service。

需要完成：

1. 工程目录骨架（分层清晰）：
   ```
   app/
   ├── main.py            # FastAPI 入口，挂载路由
   ├── config.py          # 配置管理（pydantic-settings 读 .env + config.yaml）
   ├── schemas/           # Pydantic 请求/响应模型
   ├── core/              # LLM、Embedding 等底层能力封装
   ├── retrieval/         # 检索链路（分块、BM25、向量、重排、融合）
   ├── workflow/          # LangGraph 编排、意图路由、5 条链路
   ├── services/          # 各 AI 功能业务逻辑
   ├── evaluation/        # RAGAS 评估（评测集 + 脚本）
   └── utils/             # traceId、缓存、限流、降级
   ```
2. 配置管理 `config.py`：pydantic-settings 读取 `.env` 与 `config.yaml`，统一管理 LLM（base_url / api_key / model / temperature）、ChromaDB 路径、检索参数（top_k / rerank_top_n / chunk_size / chunk_overlap）等，全部外置不硬编码
3. LLM 可插拔封装 `core/llm.py`：统一 LLMClient 抽象（chat / stream_chat），基于 OpenAI 兼容协议实现，切换 DeepSeek / Claude 等只需改配置
4. 基础日志 + 健康检查接口（`/`、`/health`）
5. requirements.txt 补充：openai、pydantic-settings、sse-starlette

要求：

- 所有配置走配置中心，禁止硬编码密钥与参数（遵守 CLAUDE.md 第 5 条）
- LLM 客户端接口统一，业务代码不直接依赖具体模型供应商

验证：

- uvicorn 启动，`/health` 正常
- 临时脚本调用 LLMClient，DeepSeek 非流式 / 流式均返回正常
- 修改 `.env` 的 model / base_url 可切换模型，无需改代码

提交：`feat: 搭建AI服务工程骨架与LLM可插拔封装`

---

## 第2轮：本地部署 Embedding / Rerank + 封装 ChromaDB

任务：本地部署 Embedding 与 Rerank 模型，封装 ChromaDB 向量库，为检索链路提供底层能力。

需要完成：

1. Embedding 封装 `core/embedding.py`：本地加载 BAAI/bge-m3（sentence-transformers），提供 embed_documents / embed_query；模型懒加载 + 单例，避免启动阻塞与重复加载
2. Rerank 封装 `retrieval/reranker.py`：本地加载 BAAI/bge-reranker-v2-m3（FlagEmbedding），提供 rerank(query, docs) 按相关度重排
3. ChromaDB 封装 `retrieval/vector_store.py`：collection 管理、文档增删、向量检索（支持 top_k）、元数据过滤（tag / 分类 / 时间）
4. requirements.txt 补充：sentence-transformers、FlagEmbedding、chromadb

要求：

- 模型懒加载：服务启动不加载，首次调用才加载
- 模型下载方式（HuggingFace 国内镜像 hf-mirror.com）写入注释或 README
- ChromaDB 本地持久化路径走配置（CHROMA_DB_PATH）

验证：

- 中文文本向量化，返回向量维度正确
- rerank 对候选文档重排，相关文档排前
- ChromaDB 写入文档后检索命中，元数据过滤生效

提交：`feat: 本地部署Embedding与Rerank模型并封装ChromaDB`

---

## 第3轮：混合检索链路（核心亮点）

任务：组装完整混合检索链路，这是整个 AI 模块的技术核心。每个环节独立可开关，为第 5 轮评估对比做准备。

需要完成：

1. 分块 `retrieval/chunking.py`：递归分块（默认）+ 父子分块（小粒度建索引、命中返回父级大块），分块大小走配置
2. 查询改写 `retrieval/query_rewrite.py`：用 LLM 将口语化查询改写为检索友好 query（可选 HyDE）
3. BM25 稀疏检索 `retrieval/bm25.py`：rank_bm25 自建内存关键词索引
4. 向量检索：复用第 2 轮 embedding + ChromaDB
5. RRF 融合 `retrieval/fusion.py`：自实现 Reciprocal Rank Fusion
6. 重排：复用第 2 轮 reranker（粗排 top-30 → 精排 top-5）
7. 元数据过滤：tag / 分类 / 时间范围
8. 组装 `retrieval/retriever.py`：对外暴露 retrieve(query) → 带溯源（source、score）的文档列表

要求：

- 双路召回、改写、重排均可独立开关，便于评估逐项对比（基线向量 → +BM25 → +改写 → +重排）
- 每个环节记录耗时，为第 6 轮 traceId 可观测预留
- 参数（top_k、rerank_top_n、chunk_size、融合权重）全部走配置

验证：

- 用几条真实日志提问，对比纯向量 vs 混合检索的命中差异
- 重排后相关文档排序提升
- 查询改写后口语化问题召回改善

提交：`feat: 实现混合检索链路（分块+改写+BM25+向量+RRF+重排）`

---

## 第4轮：LangGraph 意图路由 + 5 条功能链路 + SSE 流式

任务：用 LangGraph 编排统一入口 + 意图路由，落地 5 条功能链路，支持 SSE 流式输出。

需要完成：

1. 意图路由 `workflow/router.py`：LLM 分类为「知识问答 / 复盘总结 / 日志生成 / 代码分析 / 接口文档」5 类
2. LangGraph 状态图 `workflow/graph.py`：StateGraph 定义节点与条件边，统一入口路由到对应链路
3. 检索类链路（走第 3 轮检索链路）：
   - 知识问答：检索 → LLM 生成（带引用溯源）
   - 复盘总结：时间范围检索 → LLM 汇总周 / 月复盘
4. 生成类链路（提示词工程 + LLM）：
   - 日志生成、代码分析、接口文档生成
5. SSE 流式输出：生成类与问答类均支持流式
6. REST 接口（供 Java 调用）：统一入口 `/api/ai/chat`（chatType 字段路由），各功能独立接口
7. requirements.txt 补充：langchain、langgraph

要求：

- LangChain 只做文档解析 / 分块 / Prompt 模板等工具活，核心检索链路保持手写（不依赖 RetrievalQA 一键封装）
- 接口带输入 / 输出 Pydantic 校验，统一返回结构
- 生成接口同时输出请求 / 响应示例（遵守 CLAUDE.md 第 6 条）

验证：

- 5 类意图各测一遍，路由正确
- 问答返回带溯源，复盘按时段检索
- SSE 流式逐字输出正常

提交：`feat: LangGraph意图路由编排5条功能链路并支持SSE流式`

---

## 第5轮：RAGAS 评估调优闭环（最反内卷的亮点）

任务：搭建评测闭环，用数据证明检索优化收益，实现数据驱动调参。

需要完成：

1. 评测集 `evaluation/dataset/`：构造约 50 组「问题 + 标准答案 + 相关文档」基准集，纳入 Git 版本管理
2. 评估脚本 `evaluation/evaluate.py`：跑 RAGAS 指标——忠实度、答案相关性、上下文召回、检索命中率 Hit Rate@K、MRR
3. 指标对比表：基线（纯向量）→ +混合检索 → +查询改写 → +重排，逐步开启开关输出对比
4. 数据驱动调参：基于指标调整 top_k、chunk_size、rerank_top_n 等，记录最优配置
5. requirements.txt 补充：ragas

要求：

- 评测集与评估脚本可重复运行，结果可复现
- 调参结论以指标对比表为依据，不凭感觉（遵守 CLAUDE.md 第 12 条）
- 指标对比表沉淀到 docs/ 或本阶段文档

验证：

- 跑通评估脚本，输出完整指标
- 对比表显示逐步优化收益（命中率 / 忠实度提升）

提交：`feat: 搭建RAGAS评测集与检索调优闭环`

---

## 第6轮：工程治理（轻）—— 全链路可观测 + 配置化全面落地

任务：全链路可观测 + 配置化全面落地，体现生产级工程思维。

需要完成：

1. traceId 全链路追踪 `utils/tracing.py`：每个请求生成唯一 traceId，贯穿查询 / 召回 / 重排 / LLM 各阶段，记录各阶段耗时、召回条数、token 消耗
2. 结构化日志：以 traceId 为主键输出 JSON 结构化日志（各阶段耗时 / 用量），供阶段四跨服务联调时由 Java 落库 ai_chat_record
3. 配置化全面落地：Prompt 模板、检索 TopN、重排数量、模型参数全部外置到 config.yaml，支持动态调整不重启

要求：

- Python 侧只产出结构化 trace 日志，不直接写业务库 ai_chat_record（落库在阶段四由 Java 完成，遵守分层约束）
- 一次完整请求的日志能按 traceId 还原全链路耗时

验证：

- 发起请求，日志按 traceId 串联各阶段耗时与 token
- 修改 config.yaml 检索参数，热加载生效无需重启

提交：`feat: 全链路可观测traceId与配置化全面落地`

---

## 第7轮：工程治理（重）—— 语义缓存 / Redis 缓存 + 限流降级超时

任务：多级缓存 + 限流降级超时，完成生产级稳定性保障。

需要完成：

1. 语义缓存 `utils/cache.py`：复用 embedding 向量匹配相似问题，命中直接返回历史答案不调 LLM（相似度阈值可配）
2. Redis 结果缓存：热点问题缓存，降低 API 成本与响应延迟
3. 限流 `utils/rate_limit.py`：令牌桶算法，防突发请求打满 API 配额
4. 降级 `utils/fallback.py`：LLM 超时 / 报错自动降级返回检索结果或兜底提示
5. 超时控制：查询 / 召回 / LLM 分阶段设置超时
6. requirements.txt 补充：redis

要求：

- 语义缓存阈值走配置，注明「成本 vs 准确率」权衡（阈值太松会返回不准旧答案，是面试可讲的点）
- LLM 降级后仍返回可用结果（检索结果 / 兜底提示），不抛 500

验证：

- 相同 / 相似问题第二次命中缓存，不消耗 token
- 限流触发返回明确提示
- 模拟 LLM 超时，自动降级返回检索结果

提交：`feat: 实现语义缓存Redis缓存与限流降级超时`

---

## 阶段三完成标志

- 5 条功能链路（3 生成类 + 2 检索类）可用，统一入口意图路由正常，SSE 流式输出
- 混合检索链路完整（BM25 + 向量 + RRF 融合 + 重排 + 查询改写 + 分块 + 元数据过滤）
- RAGAS 评测集 + 指标对比表，能证明检索优化收益
- 全链路 traceId 可观测、配置化全面落地
- 语义缓存 / Redis 缓存 / 限流 / 降级 / 超时齐备
- 所有能力通过 REST 接口暴露，可供阶段四 Java 侧 WebClient 调用

完成后即可进入阶段四：跨服务联调（Java WebClient 调用 Python AI 服务）。
