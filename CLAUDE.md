# CLAUDE.md 项目全局说明

## 项目概述

项目名称：个人工作日志与文档管理平台

项目定位：面向开发者的 AI 赋能式个人工作管理系统，整合传统前后端开发 + 主流工程化技术 + 应用型 AI 能力。用于简历主力项目，主打传统企业级 CRUD 工程能力 + 应用型 AI 赋能能力。

区别于普通课堂 CRUD 项目：不是简单增删改查，而是把 AI 深度融入业务流程，实现「AI 辅助写日志、AI 代码分析、AI 问题复盘、智能检索知识库」，是当下企业流行的 AI 赋能业务系统范式。

AI 模块差异化定位：不是简单调用 LLM API，而是落地两条区别于普通「调 API」项目的核心能力：① **可评估、可调优的企业级 RAG 检索链路**（混合检索 + 重排序 + 评估闭环），用数据驱动优化检索命中率与答案质量；② **自增强报错知识库**（代码分析检索历史报错 + 用户确认归档 + count 高频统计），越用越准。

岗位适配：后端开发、全栈开发、软件开发岗，计算机校招通用。

核心价值：将 AI 能力以微服务方式嵌入传统业务系统，模拟企业真实 AI 落地场景，全程使用 AI 辅助开发，提升工程效率。不做大模型训练、不做底层算法研究、不读学术论文。

## 整体架构（固定不可修改）

本项目采用 Java 业务主服务 + Python AI 微服务 + Vue3 前端 三分层架构。

- backend-java（SpringBoot3）：负责所有业务 CRUD、用户鉴权、文件管理、数据库业务数据、跨服务调用（WebClient）、统一异常处理、接口对外暴露。不实现任何 RAG、向量检索、大模型解析逻辑。

- ai-python-service（FastAPI）：独立 AI 微服务，负责文档解析、文本分块、Embedding 向量化、ChromaDB 向量存储、RAG 检索、LLM API 调用、流式响应、AI 生成内容。对外提供 AI 能力 REST 接口供 Java 服务调用。

- frontend-vue3：Vue3 + TypeScript + Vite + Element Plus 前端工程，负责页面展示、用户交互、AI 流式对话界面、代码高亮展示、富文本日志编辑、文件上传、数据展示。

## 技术栈清单（固定版本）

### 后端业务服务 Java

- 核心框架：SpringBoot 3.x
- JDK：17（固定）
- 权限认证：SpringSecurity + JWT
- 持久层：MyBatis-Plus
- 数据库：PostgreSQL
- 服务调用：WebClient 响应式调用
- 依赖管理：Maven
- 工具：Lombok、Knife4j、全局异常处理、统一返回体、参数校验

### AI 微服务 Python

- 框架：FastAPI
- AI 应用框架：LangChain + LangGraph（工作流编排、意图路由）
- 向量数据库：ChromaDB（本地持久化）
- Embedding：BAAI/bge-m3（本地 sentence-transformers 部署，中文多语言）
- 重排序：BAAI/bge-reranker-v2-m3（本地 FlagEmbedding 部署，cross-encoder 精排）
- 关键词检索：rank_bm25（自建 BM25 稀疏检索，与向量检索互补）
- 检索融合：RRF（Reciprocal Rank Fusion，自实现）
- 检索评估：RAGAS（离线评测集 + 忠实度/相关性/召回率/命中率量化指标）
- 缓存：Redis 结果缓存（热点问题降本提速）
- 可观测：请求唯一 traceId 链路追踪（查询/召回/重排/LLM 耗时与 token 用量落库）
- 稳定性：LLM 超时降级（回退检索结果或兜底提示）
- 配置化：Prompt 模板 / 检索 TopN / 重排数量 / 模型参数走配置文件，动态调整不重启
- LLM：DeepSeek（OpenAI 兼容接口，可切换 Claude 等 OpenAI 兼容模型）
- 运行环境：Python 3.11 专属 conda 环境 ai_log311
- 依赖管理：requirements.txt
- 能力来源：LLM 走第三方开放 API；Embedding/Rerank 为本地开源推理（非训练、非微调）

### 前端

- 技术栈：Vue3 + TypeScript + Vite
- UI 组件：Element Plus
- 状态管理：Pinia
- 网络：Axios 全局拦截封装（请求拦截、响应拦截、token 校验）
- 依赖管理：package.json
- 特色：AI 流式对话、代码高亮展示、富文本日志编辑

## 项目核心功能

### 1. 传统业务模块（Java）

- 用户注册、登录、JWT 鉴权、权限基础控制
- 开发日志新增/编辑/删除/分页查询、时间线展示
- 技术问题、Bug 记录、学习笔记归档
- 日志分类、标签管理
- 文档文件上传、任务状态管理
- 对话历史记录持久化

### 2. AI 赋能模块（Python 微服务）

统一由 LangGraph 工作流入口做意图路由，分为「检索类」「生成类」「检索增强类」三条链路：

**检索类链路（核心亮点，走完整企业级检索）**

- 智能知识库问答（RAG）：核心链路为混合检索（BM25 + bge-m3 向量）→ RRF 融合 → BGE-Reranker 重排 → 元数据过滤，回答带引用溯源；查询改写、父子分块作为进阶优化项，待基线 RAGAS 评测通过后按需开启。
- AI 智能复盘总结：对一段时间日志做时间范围检索 + 汇总，输出周/月复盘（技术成长总结、问题汇总、改进建议）。

**生成类链路（提示词工程 + 可插拔模型）**

- AI 智能日志生成：输入简短工作描述，自动生成规范化结构化开发日志（工作内容、技术点、问题总结、后续计划）。
- AI 接口文档生成：粘贴接口代码/描述，生成标准化接口文档（请求参数、返回值、功能说明、调用示例）。

**检索增强类链路（自增强报错知识库）**

- AI 代码问题分析：粘贴报错/异常堆栈，先检索历史同类报错（独立 ChromaDB collection `code_error_log`，按异常类型 error_type 归并 + 高频统计），结合历史经验输出报错原因、问题定位、修复方案、规避建议；用户确认后归档，同类错误 count 累加，形成「越用越准」的自增强报错知识库。

**评估调优闭环（检索主线灵魂）**

- RAGAS 离线评测集：构造「问题 + 标准答案 + 相关文档」基准集，量化忠实度/答案相关性/上下文召回/命中率 Hit Rate@K/MRR。
- 数据驱动调参：用指标对比表验证每步优化收益（基线 → +混合检索 → +重排 → 进阶 +查询改写 / +父子分块）。

**工程治理层（生产级保障，与检索主线并列的第二亮点）**

- 结果缓存：Redis 结果缓存（热点问题降本提速）。
- 全链路可观测：每个请求唯一 traceId，记录查询耗时、召回条数、重排耗时、LLM 耗时、token 消耗，调用日志落库（复用 ai_chat_record 表）。
- 降级：LLM 超时/报错自动降级返回检索结果或兜底提示，不抛 500。
- 配置化管理：Prompt 模板、检索 TopN、重排数量、模型参数走配置文件/数据库，动态调整不重启服务。

## 数据库核心表设计

业务库（PostgreSQL）7 张核心表：

| 表名 | 说明 |
|------|------|
| user | 用户表 |
| dev_log | 开发日志表（type 区分学习/开发/问题） |
| tag | 标签表（纯标签，「分类」由 dev_log.type 承担） |
| dev_log_tag | 日志-标签关联表（多对多中间表） |
| session | AI 会话表（对话历史按会话聚合） |
| ai_chat_record | AI 对话记录表（含 traceId + 可观测字段） |
| knowledge_file | 知识库文档表（含解析状态、分块数、元数据过滤字段） |

> 向量库 ChromaDB（collections）归 ai-python-service 管理，不进业务库；共三个 collection：日志库 `dev_log_knowledge`（复盘总结检索源）、知识文档库 `knowledge_doc`（知识库问答检索源）、报错库 `code_error_log`（代码分析检索源）。
> RAGAS 评测集为 ai-python-service 侧 Git 管理的离线文件，不进业务库。

## 开发约束（必须遵守）

1. 业务 CRUD、鉴权、用户管理全部写在 backend-java，SpringBoot 只通过 WebClient HTTP 调用 Python AI 服务，Java 不直接操作向量库、不写 RAG 逻辑。
2. RAG、文档解析、Embedding、LLM 调用、ChromaDB 向量库全部在 ai-python-service FastAPI 项目，提供 REST 接口。
3. 前端代码全部位于 frontend-vue3，Vue3 + TypeScript + Element Plus。
4. 禁止将 Python 代码写入 Java 项目目录，禁止 Java 内部实现大模型 RAG。
5. 所有敏感信息：数据库密码、LLM API 密钥存放在 .env / application-dev.yml，禁止硬编码密钥，密钥文件禁止提交 git。
6. 每次修改代码，尽量给出简短说明；生成接口同时输出请求响应示例。
7. Python 侧使用 conda 环境 ai_log311（Python 3.11），新增依赖写入 requirements.txt。
8. Java 侧使用 Maven 管理依赖；前端使用 package.json 管理依赖。
9. 数据库：PostgreSQL 业务库；向量库 ChromaDB 归 Python 服务管理。
10. 做任务优先最小可用实现，不要一次性堆砌全部功能，迭代开发。
11. Embedding/Rerank 模型本地部署做推理（允许且推荐），禁止任何形式的训练、微调、LoRA、底层算法开发。
12. 检索质量优化必须以 RAGAS 评测指标为依据，评测集纳入 Git 版本管理，禁止凭感觉调参。

## 工程化能力

- Git 版本管理、规范提交记录
- 前后端分离架构
- 接口统一规范、全局异常捕获、参数校验
- AI 能力模块化封装（可插拔，企业级思想）
- AI 全链路可观测与工程治理（traceId、缓存、降级、配置化）
- Docker 容器化部署（三端 Dockerfile + docker-compose 一键编排 PostgreSQL + Redis + 三端，见阶段六）

## 开发规范与工作流

- 每轮开发前，先查看 [TargetMDDirectory/待办清单.md](TargetMDDirectory/待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 迭代式开发：每次只完成一个最小功能模块，不一次性堆砌代码
- 所有敏感密钥、数据库密码统一放在环境变量文件，禁止硬编码
- Java 只调用 Python 接口，不参与 AI 底层逻辑
- 所有功能完成后必须可运行、可测试、有接口文档

## 当前项目阶段

- 阶段一：脚手架搭建 & 基础配置初始化 ✅ 已完成
- 阶段二：Java 传统 CRUD 业务 ✅ 已完成（27 个 CRUD 接口；阶段四新增 AI 网关 5 个后共 32 个，见 docs/Java后端接口清单.md）
- 阶段三：Python AI 微服务开发（企业级检索主线）✅ 已完成（5 条链路 + RAGAS 评估 + 工程治理，接口见 docs/PythonAI接口清单.md）
- 阶段四：跨服务联调（Java WebClient ↔ Python）✅ 已完成（规划见 TargetMDDirectory/stage/stage-4.md）
- 阶段五：前端页面开发 ✅ 已完成（规划见 TargetMDDirectory/stage/stage-5.md）
- 阶段六：Docker 容器化部署 ⬜ 待开始（规划见 TargetMDDirectory/stage/stage-6.md）

后续开发顺序：
1. Python AI 能力开发（阶段三，企业级检索主线，分步迭代）✅ 已完成：
   - 2.1 基础设施：本地 Embedding/Rerank 部署、ChromaDB、LLM 可插拔封装
   - 2.2 检索链路：混合检索 + RRF + 重排（查询改写、父子分块后置为进阶优化项）
   - 2.3 LangGraph 意图路由（5 条功能链路）
   - 2.4 RAGAS 评估调优闭环（评测集 + 指标对比表）
   - 2.5 工程治理：可观测（traceId）+ 配置化（先）→ Redis 缓存 + 降级（后）
2. 跨服务联调（阶段四）✅ 已完成：
3. 前端页面开发（阶段五；传统 CRUD 页面只依赖阶段二接口，可在阶段三期间并行开发）
4. 项目优化与文档完善
5. Docker 容器化部署（阶段六，docker-compose 一键编排 PostgreSQL + Redis + 三端，见 stage-6.md）

## 绝对禁止事项

- 禁止大模型训练、微调、LoRA、底层算法/推理框架开发；本地部署开源 Embedding/Rerank 模型做推理是允许且推荐的
- 禁止阅读与实现学术 Agent 论文、复杂智能体框架
- 禁止跨目录乱写代码、混用 Java/Python 逻辑
- 禁止提交密钥、本地配置、向量库文件到 Git
