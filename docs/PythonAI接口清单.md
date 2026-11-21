# Python AI 服务接口清单（阶段三第 4A / 4B 轮）

> 阶段三第 4A 轮交付物：5 条 AI 功能链路的 REST 接口 + SSE 流式端点，供阶段四 Java WebClient 调用。
> 阶段三第 4B 轮新增：LangGraph 意图路由统一入口 `/api/ai/chat`。
> 阶段四第 2 轮 B / C 新增：知识库入库 / 删除接口（第 8 节，供 Java 日志 / 文档入库调用）。
> 阶段四第 5 轮新增：向量库 userId 隔离（日志库/文档库 metadata 加 user_id，检索/删除/重建按 user_id 过滤）。
> 在线文档：启动服务后访问 http://localhost:8000/docs（Swagger UI）。

## 0. 通用约定

### 0.1 服务与调用

- 基础地址：`http://localhost:8000`
- 请求体：`application/json`
- 无鉴权（AI 服务对内网，鉴权由 Java 侧统一处理，见阶段四联调）

### 0.2 统一返回体 `Result<T>`

所有**非流式**接口统一返回：

```json
{ "code": 200, "message": "操作成功", "data": { } }
```

`code` 与 HTTP 状态语义对齐（与 Java 后端约定一致）：

| code | 含义 |
|------|------|
| 200 | 成功 |
| 400 | 参数错误（Pydantic 校验失败） |
| 500 | 服务器内部错误（LLM / 检索异常） |

### 0.3 SSE 流式事件约定

流式接口（`/stream` 后缀）返回 `text/event-stream`，事件依次为：

| event | data | 说明 |
|-------|------|------|
| `meta` | `{...}` | 复盘=时间范围；代码分析=提取的 error_type/fingerprint 等 |
| `related_errors` | `[{error_type, fingerprint, count, ...}]` | 仅代码分析，历史同类报错（含高频次数） |
| `citations` | `[{id, content, score, source, metadata}]` | 仅检索类（问答/复盘），在首个 delta 前发送 |
| `delta` | `{"content": "增量文本"}` | LLM 逐 token 增量 |
| `trace` | `{trace_id, chat_type, duration_ms, tokens, stages}` | 第 6 轮新增：完整 traceInfo（各阶段耗时/召回条数/token 用量），在 `done` 前发送 |
| `done` | `{"status": "ok"}` | 正常结束 |
| `error` | `{"message": "错误信息"}` | 流式过程中出错 |

---

## 1. 知识库问答（检索类）

`POST /api/ai/knowledge-qa`

检索对象为文档库 `knowledge_doc`（上传的知识文档），按 `category` + 时间范围过滤（阶段四第 2 轮 C 起，检索源从日志库切到文档库）。

**请求**

```json
{
  "user_id": 1,
  "query": "SpringBoot 多数据源怎么配置",
  "category": "后端",
  "start_time": 1750000000,
  "end_time": 1760000000
}
```

（`user_id` 必填，用于向量库 userId 隔离；`category` / `start_time` / `end_time` 均可选，用于元数据过滤）

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "answer": "根据你的知识库，多数据源配置需要…… [1]",
    "citations": [
      {
        "id": "file-5-chunk0",
        "content": "多数据源配置：分别声明 DataSource、SqlSessionFactory……",
        "score": 0.92,
        "source": "vector+bm25",
        "metadata": { "category": "后端", "timestamp": 1750000000 }
      }
    ]
  }
}
```

**流式**：`POST /api/ai/knowledge-qa/stream`（请求体同上，返回 SSE：`citations` → 若干 `delta` → `done`）

---

## 2. 复盘总结（检索类）

`POST /api/ai/summary`

**请求**

```json
{ "user_id": 1, "period": "week", "focus": "Java", "tags": null, "log_type": null }
```

- `period`：`week`（近 7 天）/ `month`（近 30 天），默认 `week`
- `focus`：复盘关注点（可选），传入后按关注点检索 + 生成，缺省用通用查询词
- 也可显式传 `start_time` / `end_time`（epoch 秒）指定精确区间，优先于 `period`；`start_time > end_time` 会被拒绝（400）

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "summary": "## 技术成长总结\n……\n## 问题汇总\n……\n## 改进建议\n……",
    "period": "week",
    "start_time": 1750000000,
    "end_time": 1750604800,
    "citations": [ { "id": "...", "content": "...", "score": 0.8, "source": "bm25", "metadata": {} } ]
  }
}
```

**流式**：`POST /api/ai/summary/stream`（事件序列：`meta` → `citations` → 若干 `delta` → `done`）

---

## 3. 智能日志生成（生成类）

`POST /api/ai/log-generate`

**请求**

```json
{ "description": "今天写了用户登录接口，联调通过，踩了一个 JWT 过期时间配置的坑" }
```

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "content": "## 工作内容\n1. 完成用户登录接口……\n## 技术点\n- JWT 鉴权……\n## 问题总结\n……\n## 后续计划\n……"
  }
}
```

**流式**：`POST /api/ai/log-generate/stream`

---

## 4. 代码问题分析（检索增强）

`POST /api/ai/code-analysis`

先检索历史同类报错（含高频次数），再结合历史经验用 LLM 分析；同时提取本次报错的元信息供「确认归档」使用。

**请求**

```json
{ "code": "java.lang.NullPointerException\n    at com.demo.UserService.login(UserService.java:42)" }
```

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "content": "## 报错原因\n……（可能含「你以前犯过 N 次这类错误」）",
    "error_type": "NullPointerException",
    "fingerprint": "空指针：对象未判空",
    "root_cause": "对象为 null 时未判空",
    "solution": "调用前判空或用 Optional 兜底",
    "related_errors": [
      {
        "error_type": "NullPointerException",
        "fingerprint": "空指针：对象未判空",
        "count": 2,
        "root_cause": "对象未判空",
        "solution": "判空兜底",
        "score": 0.92
      }
    ]
  }
}
```

- `related_errors`：检索命中的历史同类报错（`count` 为累计出现次数）；无历史时为空数组
- `error_type` / `fingerprint` / `root_cause` / `solution`：本次报错提取的元信息，供下一步归档使用

**流式**：`POST /api/ai/code-analysis/stream`（事件序列：`meta` → `related_errors` → 若干 `delta` → `done`）

**归档（用户确认分析正确后才调用，按 error_type 归并 count 累加）**：`POST /api/ai/code-analysis/archive`

```json
{
  "code": "java.lang.NullPointerException\n    at com.demo.UserService.login(UserService.java:42)",
  "error_type": "NullPointerException",
  "fingerprint": "空指针：对象未判空",
  "root_cause": "对象为 null 时未判空",
  "solution": "调用前判空"
}
```

响应 `data`：`{ "fingerprint": "...", "error_type": "...", "count": 3, "root_cause": "...", "solution": "..." }`

**高频统计**：`GET /api/ai/code-analysis/stats`

```json
{
  "code": 200,
  "message": "操作成功",
  "data": [
    { "error_type": "NullPointerException", "count": 3 },
    { "error_type": "超时", "count": 1 }
  ]
}
```

---

## 5. 接口文档生成（生成类）

`POST /api/ai/api-doc`

**请求**

```json
{ "code": "GET /api/user/list?pageNum=1&pageSize=10 返回分页用户列表" }
```

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "content": "## 功能说明\n……\n## 请求方式与路径\n……\n## 请求参数\n| 名称 | 类型 | 必填 | 说明 |\n……\n## 返回值\n……\n## 调用示例\n……"
  }
}
```

**流式**：`POST /api/ai/api-doc/stream`

---

## 6. 统一入口（LangGraph 意图路由，第 4B 轮）

`POST /api/ai/chat`

一个入口承载 5 条链路：`chat_type` 显式指定则直连对应链路；未指定（`null`）则由 LLM 分类意图后分流。

**请求**

```json
{
  "chat_type": "knowledge_qa",
  "user_id": 1,
  "query": "SpringBoot 多数据源怎么配置",
  "period": "week",
  "focus": null,
  "tags": ["java"],
  "log_type": null,
  "category": "后端",
  "start_time": null,
  "end_time": null
}
```

- `chat_type`：`knowledge_qa` / `summary` / `log_generate` / `code_analysis` / `api_doc`，或 `null`（走意图分类）
- `user_id`：必填，向量库 userId 隔离维度（生成类链路不使用，但统一入口仍要求携带）
- `query`：统一主输入（问答问题 / 工作描述 / 报错文本 / 接口代码）；`summary` 可留空（走 `focus` / 默认查询词）
- 其余字段（`period` / `focus` / `tags` / `log_type` / `category` / `start_time` / `end_time`）为某几条链路专用，其余链路忽略

**响应**（统一归一化结构 `data`）

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "chat_type": "knowledge_qa",
    "content": "根据你的知识库，Java Stream 用于对集合做链式处理…… [1]",
    "citations": [ { "id": "log-java-stream-chunk0", "content": "……", "score": 0.92, "source": "vector+bm25", "metadata": {} } ],
    "meta": {},
    "related_errors": []
  }
}
```

- `content`：主文本（问答答案 / 复盘总结 / 日志 / 分析 / 文档）
- `citations`：引用溯源（仅检索类非空）
- `meta`：附加元信息（复盘=`period/start_time/end_time/focus`；代码分析=`error_type/fingerprint/root_cause/solution`）
- `related_errors`：历史同类报错（仅代码分析非空）

**流式**：`POST /api/ai/chat/stream`（请求体同上，事件序列与各链路一致：`meta`/`related_errors`/`citations` → 若干 `delta` → `done`）

**示例（未指定 chatType 走意图分类）**

```json
{ "chat_type": null, "query": "帮我总结一下本周的开发日志" }
```

LLM 分类为 `summary` 后走复盘链路，响应 `data.chat_type` 为 `"summary"`。

---

## 7. 可观测与配置热加载（第 6 轮）

### 7.1 traceId 全链路追踪

每个 AI 请求生成唯一 `traceId`，贯穿「查询/意图分类 → 召回 → 重排 → LLM」各阶段，
记录各阶段耗时、召回条数、token 用量。

- **请求头 `X-Trace-Id`（可选）**：阶段四 Java 传入自有 traceId，Python 复用并贯穿全链路；不传则 Python 本地生成。
- **响应头 `X-Trace-Id`**：本次请求的 traceId（流式 / 非流式均回写）。
- **响应头 `X-Trace-Info`（仅非流式）**：完整 traceInfo JSON（各阶段耗时 / 召回条数 / token 用量），
  供阶段四 Java 落库 `ai_chat_record.traceInfo`。
- **SSE `trace` 事件（仅流式）**：在 `done` 前下发完整 traceInfo JSON（流结束时 token 用量已齐全），
  供阶段四「流结束落库」使用。

### 7.2 结构化 trace 日志

一次请求结束时输出一行 JSON（logger 名 `app.trace`，纯 JSON 无前缀），按 `trace_id` 即可还原全链路耗时：

```json
{"trace_id": "754e80294ede43d2", "chat_type": "knowledge_qa", "duration_ms": 1234.5,
 "tokens": {"prompt": 120, "completion": 300, "total": 420},
 "stages": [
   {"name": "classify", "duration_ms": 320.1},
   {"name": "retrieval", "duration_ms": 45.2, "recall_count": 5, "vector_hits": 5, "bm25_hits": 4,
    "embed_ms": 10.1, "vector_recall_ms": 8.2, "bm25_recall_ms": 3.1, "fusion_ms": 0.4, "rerank_ms": 23.4},
   {"name": "llm", "duration_ms": 850.3, "model": "deepseek-chat"}
 ]}
```

> 分层约束（遵守 CLAUDE.md）：Python 侧只产出结构化 trace 日志，不直接写业务库 `ai_chat_record`；
> 落库由阶段四 Java 完成。
>
> 阶段耗时口径：`stages` 为扁平列表，存在父子阶段（如 `classify` 内部包含 `llm` 子阶段，耗时存在包含关系）。
> 精确总耗时以顶层 `duration_ms` 为准，勿对 `stages` 各阶段时长简单求和。

### 7.3 配置热加载

Prompt 模板、检索 TopN / 重排数量、模型参数（model / temperature / max_tokens / timeout）等
全部外置到 `config.yaml`，修改后**无需重启**即时生效（按文件 mtime 自动重载）。
敏感信息（api_key / base_url 等）仍在 `.env`，切换供应商需重启。

---

## 8. 知识库入库接口（阶段四第 2 轮 B / C 新增）

阶段四第 2 轮 B / C 新增知识库入库 / 删除接口，供 Java 在日志增删改与文件上传 / 删除时调用，
把数据写入向量库（日志→`dev_log_knowledge`、文档→`knowledge_doc`，metadata 约定见 `TargetMDDirectory/stage/stage-4.md` 第 2 轮 B / C「入库设计」）。

> 本组接口为阶段四联调前置：阶段三只交付 5 条功能链路，未提供入库接口；阶段四实现日志 / 文档入库前需先落地本组接口。

### 8.1 日志入库（写日志库 `dev_log_knowledge`）

`POST /api/ai/knowledge/ingest-log`

**请求**

```json
{
  "log_id": 1,
  "user_id": 1,
  "title": "完成用户模块开发",
  "content": "今天完成了用户注册、登录与 JWT 鉴权联调……",
  "log_type": "学习",
  "tags": ["java"],
  "timestamp": 1750000000
}
```

- `log_id`：业务库 `dev_log` 主键；`timestamp` 为 epoch 秒（Java 侧把 `create_time` 转换后传入）
- `user_id`：数据归属用户 id（写入 metadata，供检索按 userId 隔离）
- `tags`：日志标签名列表；多标签按标签冗余入库，保证按任意标签过滤都能命中

**响应**

```json
{ "code": 200, "message": "操作成功", "data": { "chunk_count": 5 } }
```

- 幂等：先 upsert 新块（同 id 覆盖、新 id 新增），再删「旧 id 中不属于新 id」的残留块，编辑日志重复入库不产生脏数据
- 入库 / 删除后内部调用 `retriever.refresh_bm25()`，避免「向量库已更新、BM25 召回陈旧」

### 8.2 文档解析入库（写文档库 `knowledge_doc`）

`POST /api/ai/knowledge/ingest-file`

**请求**

```json
{
  "doc_id": 5,
  "user_id": 1,
  "file_path": "D:/devlog/upload/2026/09/28/3f2c8a1b9d0e4f5a6b7c8d9e0f1a2b3c.pdf",
  "file_type": "pdf",
  "category": "后端",
  "timestamp": 1750000000
}
```

- `file_path`：物理文件**绝对路径**（Java 侧把 `baseDir` 解析出的绝对路径与相对文件名拼接后传入，Python 侧直接读、不做路径拼接）
- `user_id`：数据归属用户 id（写入 metadata，供检索按 userId 隔离）
- `timestamp`：上传时间戳（epoch 秒），写入 metadata 供知识库问答按时间过滤
- 逻辑：读取物理文件 → 按 `file_type`（pdf/docx/md/txt）解析文本 → 分块 → Embedding → 写文档库 `knowledge_doc` → `refresh_bm25()`
- 幂等：先 upsert 新块，再删「旧 id 中不属于新 id」的残留块

**响应**

```json
{ "code": 200, "message": "操作成功", "data": { "chunk_count": 12 } }
```

- 文件不存在 / 解析失败：返回错误码（含 `message`），Java 据此回写 `knowledge_file` 的 `FAILED + errMsg`（对应待办清单 #4）

### 8.3 删除知识库分块

`DELETE /api/ai/knowledge/{source_type}/{source_id}?user_id={user_id}`

- `source_type`：`log`（日志）/ `file`（文档），映射到对应 collection（log→`dev_log_knowledge`，file→`knowledge_doc`）；`source_id`：对应业务主键
- Query 参数 `user_id`（必填）：数据归属用户 id，删除时按 `where={source_id, user_id}` 精确清理，防止越权删他人分块
- 删除对应分块 → `refresh_bm25()`；无匹配块时静默成功（幂等）

**响应**

```json
{ "code": 200, "message": "操作成功", "data": null }
```

### 8.4 清空知识库（重建索引前置，阶段四第 5 轮）

`POST /api/ai/knowledge/rebuild/{source_type}?user_id={user_id}`

- `source_type`：`log`（日志）/ `file`（文档），映射到对应 collection（log→`dev_log_knowledge`，file→`knowledge_doc`）
- Query 参数 `user_id`（必填）：数据归属用户 id，只清空该用户的分块
- 逻辑：清空该用户分块 → `refresh_bm25()`；空库幂等返回 `deleted_count=0`
- 说明：本接口只负责「清空 + 刷新 BM25」，真正的全量重放由阶段四 Java 逐条调 `ingest-log` / `ingest-file` 完成

**响应**

```json
{ "code": 200, "message": "操作成功", "data": { "deleted_count": 20 } }
```

### 8.5 metadata 约定

日志与文档分别写入两个 collection，metadata 各归各：

- 日志库 `dev_log_knowledge`：`source_id`（logId）、`user_id`（数据归属）、`tag`（标签）、`log_type`（学习/开发/问题）、`timestamp`
- 文档库 `knowledge_doc`：`source_id`（docId）、`user_id`（数据归属）、`category`（分类）、`timestamp`

检索侧：`summary`（复盘）检索日志库（`user_id` / `tags` / `log_type` / 时间过滤）；`knowledge_qa`（知识库问答）检索文档库（`user_id` + `category` 过滤）。两者检索时都强制按 `user_id` 隔离，只命中当前用户数据。

