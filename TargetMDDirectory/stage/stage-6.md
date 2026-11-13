# 阶段六：Docker 容器化部署（全栈一键编排）

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段六开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 每轮开发前，先查看 [待办清单.md](../待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构——容器化只做「打包 + 编排 + 部署文档」，不改三端业务代码与三分层架构（遵守 CLAUDE.md「整体架构固定」）。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段五已完成：前端页面全部可用，三端本地可各自启动、全链路联调通过（前端 → Java → Python）
- 阶段二 `schema.sql`（PostgreSQL 建表脚本）可用，Java 连 PostgreSQL 正常
- 阶段三 Redis 结果缓存 / LLM 降级已完成，`requirements.txt` 已含 `redis`
- 本地模型 BAAI/bge-m3、BAAI/bge-reranker-v2-m3 已下载到 `D:/Python/models/`（stage-3 第 2 轮）

## 阶段六总目标

不动业务代码与三分层架构，只做「打包 + 编排 + 部署文档」：为 backend-java / ai-python-service / frontend-vue3 各写一份生产级 Dockerfile，用一份 docker-compose.yml 把 PostgreSQL + Redis + 三端服务一键编排，做到一条命令 `docker compose up -d` 全栈可跑、数据持久化、密钥不泄露。

最终输出：可一键部署的完整技术栈 + 部署文档（README），体现生产级部署与工程治理能力。

## 关键决策（面试可讲点 + 防返工）

开始写 Dockerfile 前先定死，避免返工：

1. **本地大模型不进镜像**：bge-m3 / bge-reranker-v2-m3 合计约 2G，打包进镜像会让镜像臃肿、且每次改代码重建都要重复传输。改为**挂载宿主模型目录**（`D:/Python/models` 走 compose volume 只读挂载），镜像只含代码 + 依赖；容器内模型路径通过环境变量覆盖 `config.yaml` 的 `models.*_path`（env 优先级 > config.yaml，见 config.yaml 头注释与 config.py）。
2. **默认 CPU 模式，GPU 模式作为可选**：容器内跑 CUDA 需 nvidia-container-toolkit + WSL2 GPU 直通，成本高、非本阶段重点。默认 `device: cpu` 让 embedding/rerank 在任何机器可跑（慢但可用）；GPU 模式作为文档说明的可选项，不阻塞主线。
3. **ChromaDB / 上传文件 / 向量数据全部走数据卷**：`chroma_db/`、`upload/` 挂载持久化，容器重建不丢数据（对应 stage-2/3 的本地存储）。
4. **PostgreSQL + Redis 用官方镜像，由 compose 管理**：容器内 Redis 用官方 `redis` 镜像；Windows 本机开发用的 Memurai 只是开发期替代（二者同为 6379 RESP 协议，Python `redis` 客户端无缝切换，业务代码零改动）。
5. **密钥安全（遵守 CLAUDE.md 约束 #5）**：`.env` / `application-dev.yml` / 数据库密码 / LLM API Key 一律通过 compose 环境变量注入，写 `.dockerignore` 排除这些文件，**禁止打进镜像、禁止提交 git**（`.gitignore` 已忽略，需确认 `.dockerignore` 同步排除）。
6. **前端多阶段构建 + nginx 反代**：`vite build` 产物丢进 nginx，由 nginx 反代 `/api` 到 backend-java，容器化后前端不再依赖 vite dev 代理。

## 开发顺序

三端 Dockerfile（各服务单容器跑通）→ docker-compose 全栈编排（依赖顺序 + 数据卷 + 环境变量）→ 部署文档 + 一键验证 + 收尾

---

## 第1轮：三端 Dockerfile + .dockerignore（单服务容器化跑通）

任务：为三个服务各写一份生产级 Dockerfile，先把「单个服务能在容器里启动、健康检查通过」跑通，为第 2 轮 compose 编排打底。

需要完成：

1. **backend-java Dockerfile**：多阶段构建——`maven:3.9-eclipse-temurin-17` 打包 → `eclipse-temurin:17-jre` 运行时镜像（体积小、无构建工具）；先拷贝 `pom.xml` 拉依赖缓存层（分层缓存，改代码不重拉依赖）
2. **ai-python-service Dockerfile**：基于 `python:3.11-slim`，`pip install -r requirements.txt`；模型目录、`chroma_db/` 不 COPY 进镜像，留作第 2 轮 volume 挂载；容器内用环境变量覆盖 `config.yaml` 的模型路径 / `device` / chroma 路径
3. **frontend-vue3 Dockerfile**：多阶段——`node:20-alpine` 执行 `npm ci && npm run build` → `nginx:alpine` 托管 `dist/`；写 `nginx.conf` 反代 `/api` 到 backend-java（`http://backend-java:8080`）
4. 三个服务的 `.dockerignore`：排除 `target/`、`node_modules/`、`dist/`、`chroma_db/`、`.env`、`application-*.yml`、模型目录、`upload/` 等，与 `.gitignore` 对齐，杜绝密钥/大数据进镜像

要求：

- 三个镜像均能 `docker build` 成功，`docker run` 后各自健康检查（Java `/health`、Python `/health`、前端首页）通过
- 不硬编码任何密钥进 Dockerfile；运行参数走环境变量
- 遵守 CLAUDE.md 约束 #1/#2/#3：三端职责边界不变，容器化不改业务逻辑

验证：

- 三个镜像构建成功，单容器 `docker run` 启动，各自健康检查可访问
- `docker images` 镜像体积合理（Java 用 jre、前端用 alpine、Python 用 slim）

---

## 第2轮：docker-compose 全栈编排（一键起停 + 数据持久化）

任务：写 `docker-compose.yml`，把 PostgreSQL + Redis + 三端服务编排成一个整体，处理依赖顺序、数据卷、环境变量，实现 `docker compose up -d` 一键起全栈。

需要完成：

1. **compose 服务清单**：`postgres`（官方镜像 + `schema.sql` 初始化建表）、`redis`（官方镜像）、`backend-java`、`ai-python-service`、`frontend-vue3`
2. **依赖顺序 + 健康检查**：`backend-java`/`ai-python-service` `depends_on` postgres/redis 并用 healthcheck 等其就绪，避免「库没起服务先崩」
3. **数据卷持久化**：`pg_data`（PostgreSQL）、`redis_data`、`chroma_db`（挂宿主 `./ai-python-service/chroma_db`）、`models`（挂宿主 `D:/Python/models`，只读）、`upload`（挂宿主 `./backend-java/upload`）
4. **环境变量注入**：数据库连接、Redis 地址、`LLM_API_KEY`、模型路径/`device`、chroma 路径等，统一从项目根 `.env` 读取注入，容器内通过 env 覆盖 `config.yaml` / `application-dev.yml` 的对应项
5. **网络与端口**：内部走 compose 默认网络（服务名互访，如 `ai-python-service:8000`、`postgres:5432`、`redis:6379`）；对外只暴露前端 `80`（或 5173）与后端 `8080` 便于调试
6. `.env.example` 补全容器化所需环境变量模板（DB 密码、LLM key、模型路径、设备类型等），真实值进 `.env` 不提交

要求：

- 一条 `docker compose up -d` 起全栈，一条 `docker compose down` 停全栈；`down -v` 才清数据（默认不清，防误删）
- 服务间用服务名通信（不写死 localhost / 本机 IP），跨平台可移植
- Redis 用官方镜像（与开发期 Memurai 同为 6379 协议，业务代码零改动）
- 遵守 CLAUDE.md 约束 #5：密钥走 .env，不写进 compose 文件、不提交

验证：

- `docker compose up -d` 后 5 个容器 healthy，`docker compose ps` 全绿
- 登录 → 新增日志（入库）→ 上传文档（解析入库）→ AI 问答（走 Redis 缓存）→ 流式 → 落库，全链路在容器内跑通
- 重启容器后（`down` 再 `up`，不 `-v`）数据仍在（PG 数据 / chroma 向量 / 上传文件未丢）

---

## 第3轮：部署文档 + 一键验证 + 收尾

任务：补齐部署文档、把容器化部署沉淀成可复现的交付物，做整体收尾，更新待办/增强清单。

需要完成：

1. **部署文档**（`docs/部署说明.md` 或 README 部署段）：前置要求（Docker Desktop + WSL2）、`.env` 配置步骤、`docker compose up -d` 启动/停止/查看日志命令、目录结构、端口说明
2. **GPU / CPU 模式说明**：文档写明默认 CPU 模式可跑通；GPU 模式需 nvidia-container-toolkit + WSL2 GPU 直通，给出可选配置步骤（不阻塞主线）
3. **密钥与镜像安全核对**：确认 `.dockerignore` 排除了 `.env`、`application-dev.yml`、模型、向量库、上传文件；`docker build` 不把密钥打进镜像
4. **待办/增强清单更新**：把已登记的「Docker 容器化」相关项从待办/增强清单移除，处理部署过程中发现的遗留项（如前端 prod 反代、跨域配置）

要求：

- 文档能让人从零按步骤一键起全栈，可复现
- 最终交付物纳入 Git 版本管理（Dockerfile / docker-compose.yml / nginx.conf / .env.example / .dockerignore / 部署文档）；`.env`、数据卷内容不提交

验证：

- 按文档从零执行一次 `docker compose up -d`，全栈可跑，主流程全链路走通
- 镜像不泄露密钥（`docker run -it <image> env` 不出现真实 key）

---

## 阶段六完成标志

- 三端各有生产级 Dockerfile（Java/Python 多阶段构建、前端 nginx 反代），`.dockerignore` 齐备
- `docker-compose.yml` 一键编排 PostgreSQL + Redis + 三端，依赖顺序 + 健康检查 + 数据卷持久化正确
- 本地模型 / 向量库 / 上传文件走 volume，容器重建不丢数据
- 密钥全部走 `.env` 注入，不进镜像、不提交 git
- 部署文档可复现，主流程在容器内端到端跑通

完成后项目进入「持续打磨」阶段：可继续做 [功能增强清单](../功能增强清单.md) 里的迭代项（语义缓存、报错混合检索等），或按需补 CI/CD。
