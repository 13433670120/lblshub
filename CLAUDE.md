# CLAUDE.md 项目全局说明

## 项目概述

项目名称：AI智能开发日志与知识库管理平台

项目定位：面向开发者的 AI 赋能式个人工作管理系统，整合传统前后端开发 + 主流工程化技术 + 应用型 AI 能力。用于简历主力项目，主打传统企业级 CRUD 工程能力 + 应用型 AI 赋能能力。

区别于普通课堂 CRUD 项目：不是简单增删改查，而是把 AI 深度融入业务流程，实现「AI 辅助写日志、AI 代码分析、AI 问题复盘、智能检索知识库」，是当下企业流行的 AI 赋能业务系统范式。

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
- AI 应用框架：LangChain
- 向量数据库：ChromaDB
- LLM：DeepSeek（OpenAI 兼容接口，可切换 Claude 等 OpenAI 兼容模型）
- 运行环境：Python 3.11 专属 conda 环境 ai_log311
- 依赖管理：requirements.txt
- 能力来源：调用第三方 LLM 开放 API，无模型训练、无微调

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

- AI 智能日志生成：用户输入简短工作描述，AI 自动生成规范、结构化的开发日志（工作内容、技术点、问题总结、后续计划）。
- AI 代码问题分析：粘贴报错/异常堆栈/问题代码，AI 分析报错原因、问题定位、修复方案、规避建议。
- AI 智能复盘总结：根据一段时间日志，AI 汇总周/月复盘，输出技术成长总结、问题汇总、改进建议。
- 轻量知识库问答（RAG）：上传笔记/日志，向量化入库（ChromaDB），AI 基于个人知识库回答技术疑问。
- AI 接口文档生成：粘贴接口代码/描述，AI 生成标准化接口文档（请求参数、返回值、功能说明、调用示例）。

## 数据库核心表设计

业务库（PostgreSQL）5 张核心表：

| 表名 | 说明 |
|------|------|
| user | 用户表 |
| dev_log | 开发日志表 |
| tag | 标签/分类表 |
| ai_chat_record | AI 对话记录表 |
| knowledge_file | 知识库文档表 |

> 向量库 ChromaDB（collections）归 ai-python-service 管理，不进业务库。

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

## 工程化能力

- Git 版本管理、规范提交记录
- 前后端分离架构
- 接口统一规范、全局异常捕获、参数校验
- AI 能力模块化封装（可插拔，企业级思想）

## 开发规范与工作流

- 迭代式开发：每次只完成一个最小功能模块，不一次性堆砌代码
- 所有敏感密钥、数据库密码统一放在环境变量文件，禁止硬编码
- Java 只调用 Python 接口，不参与 AI 底层逻辑
- 所有功能完成后必须可运行、可测试、有接口文档

## 当前项目阶段

- 阶段一：脚手架搭建 & 基础配置初始化 ✅ 已完成
- 阶段二：Java 传统 CRUD 业务（进行中）

后续开发顺序：Java 传统 CRUD 业务 => Python AI 能力开发 => 跨服务联调 => 前端页面开发 => 项目优化与文档完善

## 绝对禁止事项

- 禁止大模型训练、微调、LoRA、推理底层开发
- 禁止阅读与实现学术 Agent 论文、复杂智能体框架
- 禁止跨目录乱写代码、混用 Java/Python 逻辑
- 禁止提交密钥、本地配置、向量库文件到 Git
