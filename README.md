# 个人工作日志与文档管理平台

面向开发者的 **AI 赋能式个人工作管理系统**：传统企业级 CRUD 工程能力 + 应用型 AI 赋能能力，将 AI 以微服务方式嵌入业务系统，模拟企业真实 AI 落地场景。

区别于普通课堂 CRUD 项目，本项目把 AI 深度融入业务流程，落地两条核心能力：

- **可评估、可调优的企业级 RAG 检索链路**：混合检索（BM25 + 向量）+ RRF 融合 + 重排序 + RAGAS 评估闭环，数据驱动优化检索命中率与答案质量。
- **自增强报错知识库**：代码分析检索历史报错 + 用户确认归档 + 高频统计，越用越准。

## 技术架构（三分层，固定不可修改）

```
┌─────────────────────────────────────────────────────────────┐
│                    frontend-vue3（Vue3 + TS）                 │
│       登录鉴权 · 日志/标签/知识库 CRUD · AI 对话(SSE) · AI 工具  │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP /api（REST + SSE）
┌──────────────────────────────▼──────────────────────────────┐
│                 backend-java（SpringBoot 3）                  │
│   业务 CRUD · JWT 鉴权 · 文件管理 · WebClient 跨服务调用 · 落库   │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP（WebClient，127.0.0.1:8000）
┌──────────────────────────────▼──────────────────────────────┐
│              ai-python-service（FastAPI + LangGraph）         │
│ 文档解析 · 分块 · Embedding · ChromaDB · 混合检索 · RRF · 重排  │
│            · LLM 调用 · 流式响应 · RAGAS 评估 · 可观测            │
└─────────────────────────────────────────────────────────────┘
```

- **backend-java**：只负责业务 CRUD、鉴权、文件管理、跨服务调用，不实现任何 RAG / 向量检索 / LLM 逻辑。
- **ai-python-service**：独立 AI 微服务，承载文档解析、向量化、RAG 检索、LLM 调用、流式响应。
- **frontend-vue3**：Vue3 + TypeScript + Vite + Element Plus，负责页面交互与 AI 流式对话。

## 核心功能

### 传统业务模块（Java）
- 用户注册 / 登录 / JWT 鉴权 / 权限基础控制
- 开发日志新增 / 编辑 / 删除 / 分页查询 / 时间线展示（按日期分组）
- 标签管理、知识库文档上传与解析状态管理
- AI 会话与对话历史持久化

### AI 赋能模块（Python，统一由 LangGraph 意图路由）
| 链路 | 类型 | 说明 |
|------|------|------|
| 智能知识库问答 | 检索类 | 混合检索（BM25 + bge-m3 向量）→ RRF 融合 → BGE-Reranker 重排 → 元数据过滤，回答带引用溯源 |
| AI 智能复盘总结 | 检索类 | 对一段时间日志检索 + 汇总，输出周/月复盘（成长总结 / 问题汇总 / 改进建议） |
| AI 智能日志生成 | 生成类 | 输入简短工作描述，生成结构化开发日志，可一键回填到日志表单 |
| AI 接口文档生成 | 生成类 | 粘贴接口代码 / 描述，生成标准化接口文档 |
| AI 代码问题分析 | 检索增强类 | 检索历史同类报错 + 高频统计，输出原因 / 定位 / 方案 / 规避；确认归档后 count 累加 |

### 工程治理（生产级保障）
- **全链路可观测**：每个请求唯一 traceId，记录各阶段耗时 / 召回条数 / token 用量。
- **结果缓存**：Redis 缓存热点问题，降本提速。
- **降级与熔断**：LLM 超时 / 报错自动降级返回可用结果，不抛 500。
- **配置化**：Prompt 模板 / 检索 TopN / 重排数量 / 模型参数走 `config.yaml`，改配置不重启。
- **RAGAS 评估闭环**：离线评测集量化忠实度 / 相关性 / 召回率 / 命中率，数据驱动调参。

## 目录结构

```
AI日志管理/
├── backend-java/          # SpringBoot3 业务主服务（CRUD + 鉴权 + WebClient）
├── ai-python-service/     # FastAPI AI 微服务（RAG + LLM + 向量库）
├── frontend-vue3/         # Vue3 + TS + Element Plus 前端
├── docs/                  # 接口清单 / 设计文档
├── TargetMDDirectory/     # 阶段规划与待办清单
└── CLAUDE.md              # 项目全局说明与开发约束
```

## 技术栈

| 端 | 技术 |
|----|------|
| 后端 | SpringBoot 3 · JDK 17 · SpringSecurity + JWT · MyBatis-Plus · PostgreSQL · WebClient · Maven · Knife4j |
| AI 服务 | FastAPI · LangChain + LangGraph · ChromaDB · BAAI/bge-m3（Embedding）· BAAI/bge-reranker-v2-m3（重排）· BM25 · RRF · RAGAS · Redis · DeepSeek（OpenAI 兼容）· Python 3.11 |
| 前端 | Vue3 · TypeScript · Vite · Element Plus · Pinia · Vue Router · Axios · marked + highlight.js + DOMPurify |

## 环境要求

- **JDK 17**、**Maven**、**PostgreSQL**、**Redis**
- **Python 3.11**（本项目使用 conda 环境 `ai_log311`）
- **Node.js 18+**（前端）
- 本地 Embedding / Rerank 模型（首次运行需下载到 `config.yaml` 中配置的路径）：
  - `BAAI/bge-m3`
  - `BAAI/bge-reranker-v2-m3`

## 快速启动

依赖启动顺序：**PostgreSQL + Redis → Python AI 服务 → Java 后端 → 前端**。

### 1. 准备中间件

- 启动 PostgreSQL，创建数据库 `dev_log`。
- 启动 Redis（Windows 可用 Memurai 或 Docker）。

### 2. 启动 AI 服务（Python，端口 8000）

```bash
cd ai-python-service
conda activate ai_log311            # 或自建 Python 3.11 环境
pip install -r requirements.txt
cp .env.example .env                # 填入 LLM_API_KEY（DeepSeek / 其他 OpenAI 兼容）
uvicorn app.main:app --reload
```

> 敏感信息（LLM API Key）统一放 `.env`；非敏感参数（检索 TopN、Prompt 模板、模型路径等）在 `config.yaml`。

### 3. 启动后端（Java，端口 8080）

```bash
cd backend-java
# 首次运行先复制配置模板（application-dev.yml 含敏感信息、已被 .gitignore 忽略，clone 后不存在）
cp src/main/resources/application-dev.example.yml src/main/resources/application-dev.yml
# 编辑 application-dev.yml：配置数据库连接（密码走环境变量 DB_PASSWORD）、JWT 密钥
mvn spring-boot:run
```

启动时会自动执行 `schema.sql` 建表（幂等）。接口文档：http://localhost:8080/doc.html

### 4. 启动前端（端口 5173）

```bash
cd frontend-vue3
npm install
npm run dev
```

访问 http://localhost:5173 ，先注册账号再登录。

## 前端启动详细说明

| 命令 | 说明 |
|------|------|
| `npm install` | 安装依赖 |
| `npm run dev` | 启动开发服务器（http://localhost:5173） |
| `npm run build` | 类型检查（`vue-tsc`）+ 生产构建到 `dist/` |
| `npm run preview` | 本地预览生产构建产物 |

- 开发环境通过 Vite proxy 把 `/api` 转发到后端 `http://localhost:8080`（见 `vite.config.ts`），无跨域问题；SSE 流式请求同样走该代理。
- 登录态 token 存 `localStorage`，刷新不丢；未登录访问受保护路由自动跳登录，后端 401 自动登出跳转。
- AI 流式对话用 `fetch` 流式读取 + 手动解析 SSE 行（`EventSource` 仅支持 GET，POST 接口不可用）；AI 回复经 `marked` 渲染 + `DOMPurify` 消毒 + `highlight.js` 高亮。

## 端口与访问地址

| 服务 | 端口 | 访问地址 |
|------|------|---------|
| 前端 | 5173 | http://localhost:5173 |
| Java 后端 | 8080 | http://localhost:8080 |
| Java 接口文档（Knife4j） | 8080 | http://localhost:8080/doc.html |
| Python AI 服务 | 8000 | http://localhost:8000 |
| Python 接口文档（Swagger） | 8000 | http://localhost:8000/docs |
| PostgreSQL | 5432 | 数据库 `dev_log` |
| Redis | 6379 | 结果缓存 |

> ⚠️ Windows 下 Java 调 AI 服务请用 `127.0.0.1` 而非 `localhost`（`localhost` 可能解析成 IPv6 `::1`，而 uvicorn 默认只监听 IPv4，导致连接失败）。项目已在 `application.yml` 的 `ai-service.base-url` 配置为 `127.0.0.1`。

## 接口文档

- Java 后端共 32 个接口（阶段二 CRUD 27 个 + 阶段四 AI 网关 5 个），完整清单见 [docs/Java后端接口清单.md](docs/Java后端接口清单.md)。
- Python AI 服务接口清单见 [docs/PythonAI接口清单.md](docs/PythonAI接口清单.md)。

## 项目阶段进度

- 阶段一：脚手架搭建 & 基础配置 ✅
- 阶段二：Java 传统 CRUD 业务（27 个 CRUD 接口）✅
- 阶段三：Python AI 微服务（5 条链路 + RAGAS 评估 + 工程治理）✅
- 阶段四：跨服务联调（Java WebClient ↔ Python）✅
- 阶段五：前端页面开发 ✅
- 阶段六：Docker 容器化部署 ⬜（见 `TargetMDDirectory/stage/stage-6.md`）

## 开发约束（摘要）

- 业务 CRUD / 鉴权全部在 backend-java，Java 不直接操作向量库、不写 RAG 逻辑。
- RAG / 文档解析 / Embedding / LLM 调用 / ChromaDB 全部在 ai-python-service。
- 前端代码全部位于 frontend-vue3。
- 敏感信息（数据库密码、LLM 密钥）放 `.env` / `application-dev.yml`，禁止提交 git。
- Embedding / Rerank 本地部署只做推理，禁止训练 / 微调；检索调优以 RAGAS 评测指标为依据。

## License

[MIT](LICENSE)
