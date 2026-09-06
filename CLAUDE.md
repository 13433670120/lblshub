# CLAUDE.md 项目全局说明

## 项目概述

项目名称：AI智能开发日志与知识库管理平台

项目定位：前后端分离 + 跨语言微服务 AI 赋能项目，用于简历主力项目。主打传统企业级 CRUD 工程能力 + 应用型 AI 赋能能力，不做大模型训练、不做底层算法研究、不读学术论文。

核心价值：将 AI 能力以微服务方式嵌入传统业务系统，模拟企业真实 AI 落地场景，全程使用 AI 辅助开发，提升工程效率。

## 整体架构（固定不可修改）

本项目采用 Java 业务主服务 + Python AI 微服务 + Vue3 前端 三分层架构。

- backend-java（SpringBoot3）：负责所有业务 CRUD、用户鉴权、文件管理、数据库业务数据、跨服务调用、统一异常处理、接口对外暴露。不实现任何 RAG、向量检索、大模型解析逻辑。

- ai-python-service（FastAPI）：独立 AI 微服务，负责文档解析、文本分块、Embedding 向量化、ChromaDB 向量存储、RAG 检索、LLM API 调用、AI 生成内容。对外提供 AI 能力接口供 Java 服务调用。

- frontend-vue3：Vue3 + TypeScript + Vite + Element Plus 前端工程，负责页面展示、用户交互、AI 对话界面、文件上传、数据展示。

## 技术栈清单（固定版本）

### 后端业务服务 Java

- 核心框架：SpringBoot 3.x
- JDK：17（固定）
- 权限认证：SpringSecurity + JWT
- 持久层：MyBatis-Plus
- 数据库：PostgreSQL
- 服务调用：WebClient 响应式调用
- 依赖管理：Maven
- 工具：Lombok、Knife4j、全局异常处理、统一返回体

### AI 微服务 Python

- 框架：FastAPI
- AI 应用框架：LangChain
- 向量数据库：ChromaDB
- LLM：DeepSeek（OpenAI 兼容接口）
- 运行环境：Python 3.11 专属 conda 环境 ai-service
- 依赖管理：requirements.txt
- 能力来源：调用第三方 LLM 开放 API，无模型训练、无微调

### 前端

- 技术栈：Vue3 + TypeScript + Vite
- UI 组件：Element Plus
- 状态管理：Pinia
- 网络：Axios 全局拦截封装
- 依赖管理：package.json

## 项目核心功能

### 1. 传统业务模块（Java）

- 用户注册、登录、JWT 鉴权
- 开发日志新增/编辑/删除/分页查询
- 技术问题、Bug 记录管理
- 文档文件上传、任务状态管理
- 对话历史记录持久化

### 2. AI 赋能模块（Python 微服务）

- AI 结构化日志自动生成
- AI 代码报错智能分析
- AI 周期学习复盘总结
- 轻量 RAG 本地知识库问答
- AI 自动生成接口文档说明

## 开发约束（必须遵守）

1. 业务 CRUD、鉴权、用户管理全部写在 backend-java，SpringBoot 只通过 WebClient HTTP 调用 Python AI 服务，Java 不直接操作向量库、不写 RAG 逻辑。
2. RAG、文档解析、Embedding、LLM 调用、ChromaDB 向量库全部在 ai-python-service FastAPI 项目，提供 REST 接口。
3. 前端代码全部位于 frontend-vue3，Vue3 + TypeScript + Element Plus。
4. 禁止将 Python 代码写入 Java 项目目录，禁止 Java 内部实现大模型 RAG。
5. 所有敏感信息：数据库密码、LLM API 密钥存放在 .env / application-dev.yml，禁止硬编码密钥，密钥文件禁止提交 git。
6. 每次修改代码，尽量给出简短说明；生成接口同时输出请求响应示例。
7. Python 侧使用 conda 环境 ai-service（Python 3.11），新增依赖写入 requirements.txt。
8. Java 侧使用 Maven 管理依赖；前端使用 package.json 管理依赖。
9. 数据库：PostgreSQL 业务库；向量库 ChromaDB 归 Python 服务管理。
10. 做任务优先最小可用实现，不要一次性堆砌全部功能，迭代开发。

## 开发规范与工作流

- 迭代式开发：每次只完成一个最小功能模块，不一次性堆砌代码
- 所有敏感密钥、数据库密码统一放在环境变量文件，禁止硬编码
- Java 只调用 Python 接口，不参与 AI 底层逻辑
- 所有功能完成后必须可运行、可测试、有接口文档

## 当前项目阶段

阶段一：脚手架搭建完成 & 基础配置初始化

后续开发顺序：Java 传统 CRUD 业务 => Python AI 能力开发 => 跨服务联调 => 前端页面开发 => 项目优化与文档完善

## 绝对禁止事项

- 禁止大模型训练、微调、LoRA、推理底层开发
- 禁止阅读与实现学术 Agent 论文、复杂智能体框架
- 禁止跨目录乱写代码、混用 Java/Python 逻辑
- 禁止提交密钥、本地配置、向量库文件到 Git
