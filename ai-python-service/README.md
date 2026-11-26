# ai-python-service · AI 微服务

个人工作日志与文档管理平台的 **独立 AI 微服务**，承载文档解析、文本分块、Embedding 向量化、ChromaDB 向量存储、混合检索、RRF 融合、重排序、LLM 调用、流式响应、RAGAS 评估与可观测治理。对外提供 REST 接口供 `backend-java` 调用。

## 技术栈

FastAPI · LangChain + LangGraph（意图路由）· ChromaDB · BAAI/bge-m3（Embedding）· BAAI/bge-reranker-v2-m3（重排）· rank_bm25 · RRF · RAGAS · Redis · DeepSeek（OpenAI 兼容）· Python 3.11

## 环境要求

- Python 3.11（推荐 conda 环境 `ai_log311`）
- 本地 Embedding / Rerank 模型（首次运行需下载，约几个 GB）：
  - `BAAI/bge-m3`
  - `BAAI/bge-reranker-v2-m3`
- Redis（可选，用于结果缓存；不装则把 `config.yaml` 里 `cache.enabled` 设为 `false`）

## 快速启动

```bash
cd ai-python-service

# 1. 创建并激活 Python 3.11 环境
conda create -n ai_log311 python=3.11 -y
conda activate ai_log311

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置 LLM 密钥
cp .env.example .env
# 编辑 .env，填入 LLM_API_KEY（默认 DeepSeek，可换任意 OpenAI 兼容模型）

# 4. 配置模型路径（config.yaml 的 models 段）
#    把 embedding_model_path / reranker_model_path 改成你本机的模型目录；
#    无 GPU 时把 device 改成 cpu。模型可用国内镜像下载：
#       set HF_HUB_DISABLE_XET=1
#       hf download BAAI/bge-m3 --local-dir D:/Python/models/bge-m3 --exclude "*.DS_Store"
#       hf download BAAI/bge-reranker-v2-m3 --local-dir D:/Python/models/bge-reranker-v2-m3 --exclude "*.DS_Store"

# 5. 启动（默认 0.0.0.0:8000）
uvicorn app.main:app --reload
```

- 接口文档（Swagger）：http://localhost:8000/docs
- 默认端口：`8000`

## 五条功能链路（统一由 LangGraph 意图路由）

| 链路 | 类型 | 说明 |
|------|------|------|
| 智能知识库问答 | 检索类 | 混合检索（BM25 + bge-m3 向量）→ RRF 融合 → BGE-Reranker 重排 → 元数据过滤，回答带引用溯源 |
| AI 智能复盘总结 | 检索类 | 时间范围检索 + 汇总，输出周/月复盘 |
| AI 智能日志生成 | 生成类 | 简短描述 → 结构化开发日志 |
| AI 接口文档生成 | 生成类 | 接口代码/描述 → 标准化接口文档 |
| AI 代码问题分析 | 检索增强类 | 检索历史同类报错 + 高频统计，确认归档后 count 累加（自增强报错知识库） |

## 工程治理

- **全链路可观测**：请求唯一 traceId，记录查询/召回/重排/LLM 耗时与 token 用量。
- **结果缓存**：Redis 缓存热点问题（`config.yaml` 的 `cache` 段）。
- **降级与熔断**：LLM 超时/报错自动降级，连续失败熔断短路（`fallback` / `circuit` 段）。
- **配置化**：Prompt 模板 / 检索 TopN / 重排数量 / 模型参数全部走 `config.yaml`，改配置不重启。
- **RAGAS 评估闭环**：离线评测集量化忠实度/相关性/召回率/命中率，数据驱动调参。

## 目录结构

```
ai-python-service/
├── app/
│   ├── main.py          # FastAPI 入口
│   ├── config.py        # 读取 config.yaml + .env
│   ├── routers.py       # REST 路由
│   ├── core/            # LLM 可插拔封装、Embedding/Rerank 封装
│   ├── retrieval/       # BM25 / 向量 / RRF / 重排 / 混合检索
│   ├── workflow/        # LangGraph 意图路由 + 5 条链路
│   ├── services/        # 文档解析、分块、向量入库
│   ├── evaluation/      # RAGAS 评测
│   ├── schemas/         # Pydantic 模型
│   └── utils/           # traceId、日志等工具
├── scripts/             # 验证 / 评测 / 种子数据脚本
├── config.yaml          # 非敏感配置（可提交，含 Prompt 模板与检索参数）
├── .env.example         # 敏感配置模板（可提交）
└── requirements.txt
```

## 说明

- 敏感信息（LLM API Key）统一放 `.env`（已 gitignore）；非敏感参数（Prompt、检索 TopN、模型路径等）在 `config.yaml`。
- 向量库 ChromaDB 本地持久化在 `chroma_db/`（已 gitignore），三个 collection：`dev_log_knowledge` / `knowledge_doc` / `code_error_log`。
- Embedding / Rerank 本地部署只做推理，禁止训练 / 微调；检索调优以 RAGAS 评测指标为依据。
