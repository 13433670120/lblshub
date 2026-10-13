# 阶段三：Python AI 微服务开发（企业级检索主线）

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段三开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 每轮开发前，先查看 [待办清单.md](../待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段二已完成：Java 后端 CRUD 全链路可用（用户鉴权、日志/标签/文档/对话记录 CRUD、文件上传）
- conda 环境 `ai_log311`（Python 3.11）已创建，requirements.txt 就位
- `.env` 已配置 DeepSeek API Key（LLM_API_KEY / LLM_BASE_URL）
- 本地模型 BAAI/bge-m3、BAAI/bge-reranker-v2-m3 已下载到 `D:\Python\models\`（国内镜像 hf-mirror.com；下载命令用 `hf download`，需 `HF_HUB_DISABLE_XET=1` + `--exclude "*.DS_Store"`）
- Redis 环境可本地启动或 Docker 启动（第 7 轮用到）

## 阶段三总目标

只操作 ai-python-service 模块，完成企业级检索主线 + 5 条 AI 功能链路（含 code-analysis 检索增强的自增强报错库）+ 评估调优闭环 + 工程治理，全部能力通过 REST 接口对外暴露（供阶段四 Java 侧 WebClient 调用）。

最终输出：一条「可评估、可调优」的检索链路（混合检索 + 重排 + RAGAS 评估）+ 一个「越用越准」的自增强报错知识库，外加生产级工程治理（可观测、缓存、降级、配置化）。   

## 开发顺序

基础设施 → 检索链路 → LangGraph 意图路由 → RAGAS 评估调优 → 工程治理（可观测+配置化 → 缓存+降级）

对应 CLAUDE.md 开发顺序的 2.1 ~ 2.5 五个子步骤：

| 轮次 | 对应 CLAUDE.md | 内容 |
|------|---------------|------|
| 第 1~2 轮 | 2.1 基础设施 | 工程骨架、配置化底座、LLM 可插拔、Embedding/Rerank 本地部署、ChromaDB |
| 第 3 轮 | 2.2 检索链路 | 混合检索 + RRF + 重排（核心基线） |
| 第 4A 轮 | 2.3 意图路由（上） | 5 条功能链路 + REST 接口 + SSE 流式 |
| 第 4B 轮 | 2.3 意图路由（下） | LangGraph 意图路由 + 统一入口 /api/ai/chat |
| 第 4C 轮 | 2.3 延伸 | code-analysis 检索化 + 报错归档闭环（自增强） |
| 第 5 轮 | 2.4 评估调优 | RAGAS 评测集 + 指标对比表 |
| 第 6~7 轮 | 2.5 工程治理 | 可观测 + 配置化 → Redis 缓存 + 降级 |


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
   └── utils/             # traceId、缓存、降级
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
- 模型按 fp16/bf16 加载，目标设备 CUDA（GPU），降低显存与系统内存占用（本机 RTX 5060 8G 显存，两模型 fp16 合计约 2G）
- 模型下载方式（HuggingFace 国内镜像 hf-mirror.com）写入注释或 README；本地路径 `D:\Python\models\` 走配置，不联网重复下载
- ChromaDB 本地持久化路径走配置（CHROMA_DB_PATH）

验证：

- 中文文本向量化，返回向量维度正确
- rerank 对候选文档重排，相关文档排前
- ChromaDB 写入文档后检索命中，元数据过滤生效


---

## 第3轮：混合检索链路（核心亮点）

任务：组装完整混合检索链路，这是整个 AI 模块的技术核心。每个环节独立可开关，为第 5 轮评估对比做准备。

需要完成：

1. 分块 `retrieval/chunking.py`：递归固定大小分块（chunk_size + chunk_overlap 走配置）
2. BM25 稀疏检索 `retrieval/bm25.py`：rank_bm25 自建内存关键词索引
3. 向量检索：复用第 2 轮 embedding + ChromaDB
4. RRF 融合 `retrieval/fusion.py`：自实现 Reciprocal Rank Fusion
5. 重排：复用第 2 轮 reranker（粗排 top-30 → 精排 top-5）
6. 元数据过滤：tag / 分类 / 时间范围
7. 组装 `retrieval/retriever.py`：对外暴露 retrieve(query) → 带溯源（source、score）的文档列表

要求：

- 双路召回、重排均可独立开关，便于评估逐项对比（基线向量 → +BM25 → +重排）
- 每个环节记录耗时，为第 6 轮 traceId 可观测预留
- 参数（top_k、rerank_top_n、chunk_size、融合权重）全部走配置

验证：

- 用几条真实日志提问，对比纯向量 vs 混合检索的命中差异
- 重排后相关文档排序提升


---

## 第4A轮：5 条功能链路 + REST 接口 + SSE 流式

任务：落地 5 条功能链路的业务逻辑与对外 REST 接口，支持 SSE 流式输出。本轮暂不引入 LangGraph，用轻量 chatType 分派，为 4B 轮编排层打底。

需要完成：

1. Pydantic 校验层 `schemas/`：统一返回体 `Result[T]`（code / message / data）+ `ChatType` 枚举（knowledge_qa / summary / log_generate / code_analysis / api_doc）+ 5 类功能请求 / 响应模型
2. 5 条功能链路 `services/`（纯函数、框架无关，供 4B 轮 LangGraph 节点复用）：
   - 检索类（复用第 3 轮 `HybridRetriever.retrieve`）：
     - 知识问答 `services/knowledge_qa.py`：检索 → LLM 生成（带引用溯源）
     - 复盘总结 `services/summary.py`：时间范围检索 → LLM 汇总周 / 月复盘
   - 生成类（提示词工程 + LLM）：
     - 日志生成 `services/log_generate.py`、代码分析 `services/code_analysis.py`、接口文档生成 `services/api_doc.py`
3. Prompt 模板外置到 config.yaml（新增 `prompts:` 段），不硬编码
4. REST 接口（供 Java 调用）：独立接口 `/api/ai/knowledge-qa`、`/summary`、`/log-generate`、`/code-analysis`、`/api-doc`，统一返回体 + Pydantic 校验 + 异常处理
5. SSE 流式端点（生成类 + 问答类）：`sse-starlette` + `LLMClient.stream_chat`

要求：

- 接口带输入 / 输出 Pydantic 校验，统一返回结构
- 生成接口同时输出请求 / 响应示例（遵守 CLAUDE.md 第 6 条）
- services 层与框架解耦，4B 轮只做编排不重写业务逻辑

验证：

- 5 类各测一遍，非流式返回正确；问答返回带引用溯源、复盘按时段检索
- SSE 流式逐字输出正常


---

## 第4B轮：LangGraph 意图路由 + 统一入口

任务：用 LangGraph 编排统一入口 + 意图路由，接入 4A 轮已完成的 5 条链路。

需要完成：

1. 意图路由 `workflow/router.py`：LLM 分类为「知识问答 / 复盘总结 / 日志生成 / 代码分析 / 接口文档」5 类，未显式指定 chatType 时调用
2. LangGraph 状态图 `workflow/graph.py`：StateGraph 定义 `GraphState`（query / chatType / 检索结果 / 生成结果 / citations / 耗时），节点 classify → route → 5 链路节点 → end，条件边按意图分流
3. 统一入口 `/api/ai/chat`：`chatType` 字段路由——显式指定直连对应链路，未指定走 LLM 意图分类
4. requirements.txt 补充：langchain、langgraph

要求：

- LangChain 只做编排 / Prompt 模板等工具活，核心检索链路保持手写（不依赖 RetrievalQA 一键封装）
- 图节点只编排调用 4A 轮 services，不重复业务逻辑

验证：

- 5 类意图各测一遍，显式 chatType 直连 + 未指定时意图分类命中均正确
- 统一入口可用，SSE 流式经 graph 正常


---

## 第4C轮：code-analysis 检索化 + 报错归档闭环（增强）

任务：把 4A 轮的 code-analysis 从「纯 LLM 生成」升级为「检索历史报错 + 高频统计 + 用户确认归档」的自增强闭环，区别于「裸调 LLM」。

需要完成：

1. 独立报错库 `app/retrieval/error_store.py`：ChromaDB 独立 collection `code_error_log`，以「异常类型 error_type」为 key 做 upsert 合并（同类异常 count 累加），提供 search / archive / stats / reset
2. 检索增强 code-analysis：`app/services/code_analysis.py` 改为 analyze / stream_analyze——先检索历史同类报错（带 count）→ 拼 Prompt → LLM 生成；error_type 正则确定性提取，root_cause / solution / fingerprint 由 LLM 提取供归档
3. 归档服务 `app/services/error_archive.py`：用户确认后归档（分析只读不写），复用分析阶段元信息，不额外调 LLM
4. REST 接口：改造 /code-analysis（返回 related_errors + 提取元信息），新增 POST /code-analysis/archive、GET /code-analysis/stats
5. 冷启动种子 `scripts/seed_error_logs.py`（幂等，含同指纹归并演示）

要求：

- 报错库独立 collection，与知识库 dev_log_knowledge 隔离，不进 PostgreSQL（Python 只写自己管的 ChromaDB）
- error_type 正则确定性提取作为归并键（不依赖 LLM 自由文本），同类异常稳定归并、count 累加
- 用户确认后才归档，避免 LLM 误判污染报错库
- 归档不额外调 LLM；enable_history 开关支持「纯 LLM vs 检索增强」对比

验证：

- 种子脚本灌入后，两条 NPE 按 error_type 归并 count=2，stats 显示 NullPointerException:2
- 检索 NPE 文本能召回历史 NPE（count 正确带出）
- /archive 归档同 error_type count 累加（即便 fingerprint 措辞不同）；分析接口多次调用不污染库

> 后续衔接：4B 编排 code-analysis 用 analyze/stream_analyze；阶段四转发 /archive、/stats；阶段五加「确认归档」按钮（详见待办清单 #9/#10/#11）。


---

## 第5轮：RAGAS 评估调优闭环（最反内卷的亮点）

任务：搭建评测闭环，用数据证明检索优化收益，实现数据驱动调参。基线不达标时按需开启进阶优化（查询改写、父子分块）。

需要完成：

1. 评测集 `evaluation/dataset/`：构造约 50 组「问题 + 标准答案 + 相关文档」基准集，纳入 Git 版本管理
2. 评估脚本 `evaluation/evaluate.py`：跑 RAGAS 指标——忠实度、答案相关性、上下文召回、检索命中率 Hit Rate@K、MRR
3. 指标对比表：基线（纯向量）→ +混合检索 → +重排，逐步开启开关输出对比
4. 数据驱动调参：基于指标调整 top_k、chunk_size、rerank_top_n 等，记录最优配置
5. 进阶优化（按需，评测不达标再上）：查询改写 `retrieval/query_rewrite.py`（LLM 改写口语化查询）、父子分块（小粒度建索引、命中返回父级大块），开启后补一列对比指标
6. requirements.txt 补充：ragas

要求：

- 评测集与评估脚本可重复运行，结果可复现
- 调参结论以指标对比表为依据，不凭感觉（遵守 CLAUDE.md 第 12 条）
- 指标对比表沉淀到 docs/ 或本阶段文档

验证：

- 跑通评估脚本，输出完整指标
- 对比表显示逐步优化收益（命中率 / 忠实度提升）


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


---

## 第7轮：工程治理（重）—— Redis 结果缓存 + LLM 降级

任务：结果缓存 + LLM 降级，完成生产级稳定性保障。

需要完成：

1. Redis 结果缓存 `utils/cache.py`：热点问题缓存，降低 API 成本与响应延迟
2. 降级 `utils/fallback.py`：LLM 超时 / 报错自动降级返回检索结果或兜底提示
3. requirements.txt 补充：redis

要求：

- LLM 降级后仍返回可用结果（检索结果 / 兜底提示），不抛 500
- 缓存 key 设计清晰（按问题 + 检索参数区分），避免返回过期 / 错配结果

验证：

- 相同问题第二次命中缓存，不消耗 token
- 模拟 LLM 超时，自动降级返回检索结果


---

## 阶段三完成标志

- 5 条功能链路（2 生成类 + 2 检索类 + 1 检索增强类）可用，统一入口意图路由正常，SSE 流式输出
- 混合检索链路完整（BM25 + 向量 + RRF 融合 + 重排 + 查询改写 + 分块 + 元数据过滤）
- RAGAS 评测集 + 指标对比表，能证明检索优化收益
- 全链路 traceId 可观测、配置化全面落地
- Redis 结果缓存 / LLM 降级齐备
- 所有能力通过 REST 接口暴露，可供阶段四 Java 侧 WebClient 调用

完成后即可进入阶段四：跨服务联调（Java WebClient 调用 Python AI 服务）。
