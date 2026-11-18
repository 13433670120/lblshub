# 阶段四：跨服务联调（Java WebClient ↔ Python AI 微服务）

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段四开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 每轮开发前，先查看 [待办清单.md](../待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段三已完成：5 条 AI 功能链路 + SSE 流式 + traceId + 全部 REST 接口就绪，Python 服务可独立启动并用 curl/Postman 调通
- 阶段二后端 27 个接口可用，`ai_chat_record` 表已含 traceId / traceInfo / docId 字段
- 前端尚未开发（阶段五），本阶段用 Postman/Apifox 或 curl 验证，不依赖前端

## 阶段四总目标

主要操作 backend-java（知识库入库需在 ai-python-service 新增入库 / 删除接口，属联调必要前置），通过 WebClient 调用 Python AI 服务，打通「前端/外部 → Java → Python → 返回」完整链路，AI 对话数据真实落库 `ai_chat_record`。

最终输出：AI 网关接口 + SSE 流式透传 + traceId 全链路落库 + 降级兜底，整套链路可端到端跑通，为阶段五前端提供稳定接口。

## 关键原则（防返工）

- **接口以阶段三为准**：Python 侧 AI 接口的路径、请求/响应体以阶段三第 4 轮定义为唯一权威。本阶段只做「对接」，不另造一套接口规范；阶段三接口若有调整，本阶段随之对齐即可。
- **本阶段重心在 Java 侧**：WebClient 封装、SSE 透传、traceId 传递、落库、降级——这些不依赖 Python 接口细节，是联调的核心工程活。
- **Java 只转发与落库，不实现任何 RAG/LLM 逻辑**（遵守 CLAUDE.md 第 1、2 条）。

## 开发顺序

WebClient 底座 → AI 网关接口 + 5 条链路转发 → 知识库入库（日志库） → 知识库入库（文档解析） → SSE 流式透传 → traceId 落库 → 降级 + 全链路验证

---

## 第1轮：WebClient 响应式调用底座

任务：封装 WebClient 调用 AI 服务的公共能力，为后续各轮打底。

需要完成：

1. WebClient Bean 配置：连接池（Reactor Netty）、连接/读写超时、最大响应字节（避免 SSE 大响应被截断）
2. AI 服务配置项：`ai-service.base-url`（默认 `http://localhost:8000`）、超时时间全部外置到 application.yml（非敏感可提交；本地 dev 如需覆盖可在 application-dev.yml 追加 `ai-service` 段）
3. 通用封装 `AiServiceClient`：统一 GET/POST 调用、响应解包、错误转换（Python 返回错误 → 抛 BusinessException，不裸抛 500）
4. 统一异常处理：Python 超时 / 连接不可用 → 捕获并转友好错误码与提示

要求：

- AI 服务地址、超时全部走配置，禁止硬编码
- 遵循响应式编程（WebClient 非阻塞），不阻塞 Servlet 线程
- 不实现任何业务逻辑，只做调用底座

验证：

- Java 侧 WebClient 调 Python `/health` 成功
- 停掉 Python 服务，调用返回友好错误而非堆栈

---

## 第2轮 A：AI 网关接口 + 5 条链路转发

任务：新增 Java AI 网关 Controller，对外暴露统一 AI 入口，内部转发 Python。本轮**纯 Java 转发**，对接的 Python 侧 5 条链路与 code-analysis 检索化的归档/统计接口均已就绪。

需要完成：

1. AI 网关 Controller：对外统一入口 `POST /api/ai/chat`（chatType 字段路由），接收 query/sessionId/chatType/参数 → WebClient 转 Python 对应接口 → 返回 Result
2. 对接 5 条链路：知识问答、复盘总结、日志生成、代码分析、接口文档（对应阶段三各功能接口，接口细节以阶段三为准）
3. 处理待办清单 #8：Java 网关一并转发 code-analysis 检索化新增的 `POST /api/ai/code-analysis/archive`（确认归档）与 `GET /api/ai/code-analysis/stats`（高频统计），不能只对接 5 条原链路
4. 处理待办清单 #11：统一入口 `/api/ai/chat` 的字段映射——Java 侧把 code_analysis/api_doc 的 `code`、log_generate 的 `description` 映射到 Python 统一入口的 `query`（阶段三已把各链路输入收编到 query）

要求：

- Java 只做转发，不实现任何 RAG / 向量检索 / LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）
- AI 网关接口同样走 JWT 鉴权 + 用户数据权限隔离
- 生成接口同时输出请求/响应示例（遵守 CLAUDE.md 第 6 条）

验证：

- 5 类意图各调一遍，Java 转 Python 正常返回
- code-analysis 的 /archive、/stats 转发正常

---

## 第2轮 B：知识库入库闭环（日志库）

任务：打通「日志 → 向量库 `dev_log_knowledge` 写入 → 删除清理」的日志入库闭环。Python 侧新增日志入库 / 删除接口，Java 侧在日志增删改时同步触发。

> 前置说明：阶段三只交付了 5 条功能链路与检索 / 分块 / Embedding 等底层能力，未提供任何「解析入库」REST 接口（见待办 #6，入库接口延后到阶段四）。本轮落地日志库入库，文档库入库在 C 轮。检索侧已就绪：`summary`（复盘总结）检索日志库 `get_retriever()`，无需改动。

需要完成：

1. 日志入库：Python 新增 `ingest-log` 接口；Java 在日志新增 / 编辑 / 删除时同步触发，写入 / 清理日志库
2. 删除接口：Python 新增 `DELETE /api/ai/knowledge/{source_type}/{source_id}`（`source_type` ∈ {log, file}，一次实现两个分支；本轮验证 log 分支，file 分支随 C 轮文档入库验证）
3. 处理待办 #6（日志库部分）：入库 / 删除后调用 `get_retriever().refresh_bm25()`，避免「向量库已更新、BM25 召回陈旧」

### 入库设计（日志库 dev_log_knowledge）

| collection | 存什么 | 检索方 | 分块 id 前缀 | metadata 字段 |
|-----------|--------|--------|-------------|--------------|
| `dev_log_knowledge`（已有） | 开发日志 `dev_log` | summary（复盘总结） | `log-{logId}-t{k}-chunk{j}` | `source_id=logId`、`tag=日志标签`、`log_type`（值来自 dev_log.type：学习/开发/问题）、`timestamp=create_time` |

- 写 `source_id` / `timestamp`，删除时按 `source_id` 精确清理，与业务逻辑删除一一对应。`source_id` 是删除定位字段、非检索过滤字段，代码无常量（检索过滤字段常量见 `vector_store` 的 `FIELD_TAG` / `FIELD_TYPE` / `FIELD_CATEGORY` / `FIELD_TIMESTAMP`），入库与删除两侧拼写必须一致。
- 日志标签：`tag` 存单个标签字符串（检索 `tags` 过滤用 `$in` 匹配单值 `tag`，语义不变）；多标签日志按标签冗余入库（每个标签一份 chunk），保证按任意标签过滤都能命中；无标签时 `tag` 置空、仅一份 chunk。此时分块总数 = 分块数 × 标签数（无标签时 = 分块数），`chunk_count` 按实际写入数回写。
- 分块 id 唯一性（关键）：日志库 id 用 `log-{logId}-t{k}-chunk{j}`，`j` 为分块序号（0 起）、`k` 为标签序号（0 起，无标签时 `k` 恒 0）。多标签冗余必须靠 `k` 区分，否则同 `logId` 同分块在多个标签下 id 冲突——ChromaDB `add` 对已存在 id 不覆盖，会导致除首个标签外的块丢失。

### Python 侧新增接口（本轮前置，需先落地）

1. 日志入库 `POST /api/ai/knowledge/ingest-log`（写日志库 `dev_log_knowledge`）
   - 请求：`{ "log_id": 1, "title": "...", "content": "...", "log_type": "学习", "tags": ["java"], "timestamp": 1750000000 }`（`timestamp` 为 epoch 秒，Java 侧把 `create_time` 转换后传入）
   - 逻辑：`title + content` 拼接 → 分块 → Embedding → 写日志库（metadata 如上）→ `get_retriever().refresh_bm25()`（刷新日志库 BM25）
   - 幂等：先 upsert 新块（同 id 覆盖、新 id 新增），再删「旧 id − 新 id」残留块；编辑日志重复入库不产生脏数据
   - 响应：`{ "chunk_count": 5 }`

2. 删除 `DELETE /api/ai/knowledge/{source_type}/{source_id}`
   - `source_type` ∈ {`log`, `file`}：映射到对应 collection（log→`dev_log_knowledge`，file→`knowledge_doc`）
   - 按 `where={source_id}` 删除对应块 → refresh 对应 retriever 的 BM25（log → `get_retriever()`，file → `get_doc_retriever()`）；无匹配块时静默成功（幂等）
   - 说明：本接口一次实现 log / file 两分支；本轮只验证 log 分支，file 分支随 C 轮文档入库验证

### Java 侧触发

1. 日志入库：`DevLog` 新增 / 编辑 / 删除时一并触发（异步）Python `ingest-log` / `delete`；**失败仅告警不阻断日志 CRUD**（AI 服务不可用时日志仍可正常增删改查，向量库一致性靠后续「重建索引」兜底）

要求：

- Java 只做转发、触发，不实现任何 RAG / 向量检索 / LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）
- 入库链路失败不阻断主业务：日志 CRUD 失败仅告警
- 生成接口同时输出请求/响应示例（遵守 CLAUDE.md 第 6 条）

验证：

- 新增日志 → 向量库出现 `log-{logId}-chunk*` 分块；编辑日志 → 旧块替换；删除日志 → 对应分块删除
- 入库后调 `/api/ai/summary` 能检索到日志（tag / log_type / 时间过滤生效）

---

## 第2轮 C：知识库入库闭环（文档解析）

任务：打通「上传文档 → 解析 → 向量库 `knowledge_doc` 写入 → 状态回写」的文档入库闭环。Python 侧新增文档解析入库接口，Java 侧在文件上传 / 删除时触发。

> 前置说明：文档入库含「物理文件解析」，是全新的独立能力（阶段三无此能力），需新增 pdf / docx 解析依赖并写入 requirements.txt。检索侧已就绪：`knowledge_qa` 已从日志库切到文档库（`get_doc_retriever` + `category` 过滤，见 `vector_store.get_doc_vector_store` / `knowledge_qa.retrieve_docs`），无需改动。

需要完成：

1. 文档解析入库：Python 新增 `ingest-file` 接口；Java 在文件上传落库后异步触发
2. 文件状态回写：上传立即返回 `PENDING`，后台解析先置 `PARSING`，成功回写 `DONE + chunkCount`，失败回写 `FAILED + errMsg`（异步，避免上传接口被重解析拖慢）
3. 处理待办 #4：解析时物理文件不存在 → 回写 `status=FAILED` + `errMsg`，不让解析链路抛异常崩掉
4. 处理待办 #6（文档库部分）：入库 / 删除后调用 `get_doc_retriever().refresh_bm25()`
5. 文件删除：`/api/file/{id}` 与 `/api/knowledge-file/{id}` 删除时同步调用 Python `delete`（file 分支，接口已在 B 轮实现）

### 入库设计（文档库 knowledge_doc）

| collection | 存什么 | 检索方 | 分块 id 前缀 | metadata 字段 |
|-----------|--------|--------|-------------|--------------|
| `knowledge_doc`（本轮新增） | 上传文档 `knowledge_file` | knowledge_qa（知识库问答） | `file-{docId}-chunk{j}` | `source_id=docId`、`category=分类`、`timestamp=上传时间` |

- 写 `source_id` / `timestamp`，删除时按 `source_id` 精确清理；`source_id` 是删除定位字段、非检索过滤字段，拼写约定见 B 轮。
- 文档无 `tag` / `log_type`，检索走 `category` 过滤；文档库无 log_type。
- 分块 id：`file-{docId}-chunk{j}`，`j` 为分块序号（0 起），单文档无标签冗余问题。

### Python 侧新增接口（本轮前置，需先落地）

1. 文档解析入库 `POST /api/ai/knowledge/ingest-file`（写文档库 `knowledge_doc`）
   - 请求：`{ "doc_id": 5, "file_path": "D:/…/upload/2026/09/28/xxx.pdf", "file_type": "pdf", "category": "后端" }`（`file_path` 为**绝对路径**：Java 侧把 `FileStorageProperties.baseDir` 解析出的绝对路径与相对文件名拼接后传入，Python 侧直接读、不做路径拼接）
   - 逻辑：读取物理文件（绝对路径）→ 按 `file_type`（pdf/docx/md/txt）解析文本 → 分块 → Embedding → 写文档库（metadata 如上）→ `get_doc_retriever().refresh_bm25()`（刷新文档库 BM25）
   - 幂等：先 upsert 新块，再删「旧 id − 新 id」残留块
   - 文件不存在 / 解析失败：返回错误信息（不抛 500），Java 据此回写 `FAILED + errMsg`
   - 响应：`{ "chunk_count": 12 }`
   - 依赖：pdf/docx 解析库（pypdf / python-docx 等）写入 requirements.txt（遵守 CLAUDE.md 第 7 条）

### Java 侧触发与状态回写

1. 文件解析：`FileServiceImpl.upload` 落库后异步触发 Python `ingest-file`（异步，避免上传接口被重解析拖慢）
2. 文件删除：`/api/file/{id}` 与 `/api/knowledge-file/{id}` 删除时一并触发（异步，失败仅告警不阻断）Python `delete`（清向量库对应块）

要求：

- Java 只做转发、触发与状态回写，不实现任何 RAG / 向量检索 / LLM / 文档解析逻辑（遵守 CLAUDE.md 第 1、2 条）
- 文件解析失败回写 FAILED 而非抛异常
- 生成接口同时输出请求/响应示例（遵守 CLAUDE.md 第 6 条）

验证：

- 上传文件 → 异步解析 → 状态从 PENDING 经 PARSING 变 DONE（或 FAILED），chunkCount 正确
- 文件缺失场景回写 FAILED + errMsg，服务不崩
- 入库后调 `/api/ai/knowledge-qa` 能检索到文档（category 过滤生效）

---

## 第3轮：SSE 流式透传

任务：Java 透传 Python 的 SSE 流式输出，让调用方能逐字看到 AI 回复。

需要完成：

1. 消费 Python SSE 流：WebClient 以 `Flux<ServerSentEvent>` 流式读取 Python 返回
2. 透传给调用方：Java 网关接口以 `text/event-stream` 转发，逐块输出，不先聚合
3. 流结束落库：流结束后把完整 answer 写入 `ai_chat_record`
4. 中断处理：调用方断开时取消上游流，避免资源泄漏

要求：

- 全程响应式流，禁止先把内容缓存成完整字符串再一次性返回（违背流式初衷）
- 流式中异常也发终止事件给调用方，不静默断开

验证：

- 调用 AI 对话，逐字/逐块收到输出
- 流结束后对话记录落库
- 中途断开，上游流正常取消，无连接泄漏

---

## 第4轮：traceId 全链路贯穿 + 对话记录落库

任务：让一次 AI 请求从 Java 到 Python 全程携带唯一 traceId，并把 Python 返回的各阶段耗时/用量落库，形成可观测闭环。

需要完成：

1. traceId 生成与传递：Java 生成唯一 traceId → 通过请求头传给 Python → Python 用该 traceId 记录查询/召回/重排/LLM 各阶段耗时
2. 对话记录落库：AI 请求/响应完整写入 `ai_chat_record`（sessionId、query、answer、chatType、docId、traceId、traceInfo）
3. traceInfo 落库：Python 返回的耗时/召回条数/token 用量 JSON 存 `traceInfo` 字段
4. 会话标题自动填充：新会话首条 query 截断生成标题（对接阶段二 Session 逻辑）

要求：

- traceId 贯穿 Java→Python 全链路，一次请求一个 id（遵守 CLAUDE.md 可观测要求）
- 落库是旁路，失败不影响 AI 响应正常返回，只记日志告警

验证：

- 发起 AI 对话，`ai_chat_record` 出现完整记录（含 traceId / traceInfo）
- 用 traceId 能还原一次请求的全链路耗时

---

## 第5轮：降级兜底 + 全链路端到端验证

任务：Python 服务异常时的降级兜底 + 全链路联调验证，确保生产级稳定性。

需要完成：

1. Python 不可用/超时兜底：AI 网关返回友好提示（如「AI 服务暂不可用，请稍后再试」），不抛 500、不长时间卡死
2. 全链路端到端验证：登录 → 新增日志（入库）→ 上传文档（解析入库）→ AI 问答 → 复盘 → 流式 → 落库 → 查询对话历史，走通主流程
3. 重建索引兜底：补上「失败仅告警」留下的自愈手段——Python 新增清空日志库的 rebuild 接口；Java 新增「重建索引」管理入口，从 `dev_log` 全量重放日志 + 标签（逐条调 `ingest-log`），修复 AI 服务不可用期间的漏增 / 漏改 / 漏删
4. 接口清单补充：把 AI 网关接口补进 `docs/Java后端接口清单.md`

要求：

- 降级返回明确错误码 + 提示，前端（阶段五）可据此展示
- 主流程全链路无报错、数据正确、traceId 可追踪

验证：

- 停掉 Python 服务，调 AI 网关返回友好错误码
- 全链路走通一遍，数据完整落库，对话历史可查
- 模拟漏同步（漏增/漏删）后触发重建索引，向量库与业务库恢复一致

---

## 阶段四完成标志

- Java 通过 WebClient 调用 Python 5 条链路全部可用（含 code-analysis 的 /archive、/stats）
- SSE 流式透传正常，逐字输出，流结束后落库
- traceId 贯穿全链路，`ai_chat_record` 落库完整（含 traceInfo）
- 知识库入库闭环（日志 + 文档解析）：日志增删改、文档上传 / 删除均写入或清理向量库，文档状态回写 DONE/FAILED，文件缺失回写 FAILED
- Python 不可用/超时降级兜底，不抛 500
- 重建索引可用：日志库可清空并从业务库 `dev_log` 全量重建，修复漏增/漏改/漏删

完成后即可进入阶段五：前端页面开发。
