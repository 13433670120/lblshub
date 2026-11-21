# Java 后端接口清单

> 阶段二收尾交付物，覆盖 backend-java 全部对外 REST 接口，供 Postman/Apifox 独立测试与前端联调对照。
> 在线文档：启动服务后访问 http://localhost:8080/doc.html（Knife4j）。

## 0. 通用约定

### 0.1 服务与鉴权

- 基础地址：`http://localhost:8080`
- 鉴权方式：JWT（HTTP Bearer）。登录/注册接口免鉴权，其余接口需在请求头携带
  `Authorization: Bearer <token>`（token 由登录接口返回）。
- 未携带/无效 token → HTTP 401，返回 `{"code":401,"message":"未登录或登录已过期","data":null}`。
- 数据越权（操作他人数据）→ HTTP 403，返回 `{"code":403,"message":"无权限访问","data":null}`。

### 0.2 统一返回体 `Result<T>`

所有接口统一返回：

```json
{ "code": 200, "message": "操作成功", "data": { } }
```

状态码枚举（`code` 与 HTTP 状态语义对齐）：

| code | 含义 |
|------|------|
| 200 | 成功 |
| 400 | 参数错误（校验失败 / 业务规则拦截） |
| 401 | 未登录或登录已过期 |
| 403 | 无权限访问 |
| 404 | 资源不存在 |
| 500 | 服务器内部错误 |

### 0.3 分页返回体 `PageResult<T>`

所有分页接口的 `data` 均为：

```json
{
  "records": [],      // 当前页数据列表
  "total": 0,         // 总条数
  "pageNum": 1,       // 当前页码
  "pageSize": 10,     // 每页条数
  "pages": 0          // 总页数
}
```

分页入参约定：`pageNum`（默认 1）、`pageSize`（默认 10，上限 500）。

### 0.4 数据权限与删除约定

- **数据权限**：所有业务数据均按当前登录用户隔离，接口只返回/操作当前用户自己的数据；跨用户访问一律 403/404。
- **逻辑删除**：所有删除均为逻辑删除（`deleted` 字段置 1），数据库记录不物理清除；查询自动过滤已删除数据。
- **级联清理**：日志删除同步清理标签关联；标签删除同步解除与日志的关联；会话删除级联删除其下对话记录；文件/文档删除同步尽力清理本地物理文件。

---

## 1. 用户模块（3 个接口）

Base Path：`/api/user`

### 1.1 用户注册

- **POST** `/api/user/register`　（免鉴权）
- 说明：用户名唯一（3-32 位），密码 BCrypt 加密存储，注册后角色默认为 `USER`。

请求体：

```json
{
  "username": "zhangsan",
  "password": "123456",
  "nickname": "张三",
  "email": "zhangsan@example.com"
}
```

响应（data 为用户信息，不含密码）：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "id": 1,
    "username": "zhangsan",
    "nickname": "张三",
    "email": "zhangsan@example.com",
    "role": "USER",
    "createTime": "2026-09-28T10:00:00"
  }
}
```

### 1.2 用户登录

- **POST** `/api/user/login`　（免鉴权）
- 说明：校验用户名密码，成功返回 JWT token 与用户信息。

请求体：

```json
{ "username": "zhangsan", "password": "123456" }
```

响应：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "token": "eyJhbGciOiJIUzI1NiJ9...",
    "user": {
      "id": 1,
      "username": "zhangsan",
      "nickname": "张三",
      "email": "zhangsan@example.com",
      "role": "USER",
      "createTime": "2026-09-28T10:00:00"
    }
  }
}
```

### 1.3 获取当前登录用户信息

- **GET** `/api/user/info`　（需鉴权）
- 说明：通过 Authorization 请求头解析当前用户。

响应 `data` 同注册返回的用户信息结构。

---

## 2. 开发日志模块（5 个接口）

Base Path：`/api/dev-log`

日志类型 `type`：`学习` / `开发` / `问题`；发布状态 `status`：`DRAFT`（草稿）/ `PUBLISHED`（已发布）。

### 2.1 新增日志

- **POST** `/api/dev-log`　（需鉴权）

请求体：

```json
{
  "title": "完成用户模块开发",
  "content": "今天完成了用户注册、登录与 JWT 鉴权联调...",
  "type": "开发",
  "status": "PUBLISHED",
  "tagIds": [1, 2]
}
```

响应（data 含关联标签列表）：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "id": 1,
    "title": "完成用户模块开发",
    "content": "今天完成了用户注册、登录与 JWT 鉴权联调...",
    "type": "开发",
    "status": "PUBLISHED",
    "createTime": "2026-09-28T10:00:00",
    "updateTime": "2026-09-28T10:00:00",
    "tags": [ { "id": 1, "name": "SpringBoot", "createTime": "2026-09-27T09:00:00" } ]
  }
}
```

### 2.2 修改日志

- **PUT** `/api/dev-log/{id}`　（需鉴权）
- 说明：修改内容并重建标签关联（请求体同新增，`tagIds` 为最新标签全集）。

### 2.3 删除日志

- **DELETE** `/api/dev-log/{id}`　（需鉴权）
- 说明：逻辑删除日志，并同步逻辑删除其标签关联。

响应：`{"code":200,"message":"操作成功","data":null}`

### 2.4 查询日志详情

- **GET** `/api/dev-log/{id}`　（需鉴权）
- 响应 `data` 同新增返回结构（含标签列表）。

### 2.5 分页查询日志

- **GET** `/api/dev-log`　（需鉴权）

Query 参数：

| 参数 | 类型 | 说明 |
|------|------|------|
| pageNum | int | 页码，默认 1 |
| pageSize | int | 每页条数，默认 10，上限 500 |
| type | string | 类型筛选（学习/开发/问题） |
| tagId | long | 标签 id 筛选（含该标签的日志） |
| startTime | string | 起始时间（含），`yyyy-MM-dd HH:mm:ss` |
| endTime | string | 结束时间（含），`yyyy-MM-dd HH:mm:ss` |

响应 `data` 为分页结构，`records` 元素为日志 VO（含标签）。

---

## 3. 标签模块（5 个接口）

Base Path：`/api/tag`

标签为纯标签表，「分类」由 `dev_log.type` 承担。同一用户下标签名唯一。

### 3.1 新增标签

- **POST** `/api/tag`　（需鉴权）

请求体：

```json
{ "name": "SpringBoot" }
```

响应：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": { "id": 1, "name": "SpringBoot", "createTime": "2026-09-28T10:00:00" }
}
```

### 3.2 修改标签

- **PUT** `/api/tag/{id}`　（需鉴权）　请求体同新增 `{ "name": "SpringBoot2" }`

### 3.3 删除标签

- **DELETE** `/api/tag/{id}`　（需鉴权）
- 说明：逻辑删除标签，并同步解除与所有日志的关联。

### 3.4 查询标签详情

- **GET** `/api/tag/{id}`　（需鉴权）

### 3.5 分页查询标签

- **GET** `/api/tag`　（需鉴权）

Query 参数：`pageNum`、`pageSize`、`name`（标签名关键字，模糊匹配）。

---

## 4. 知识库文档模块（5 个接口）

Base Path：`/api/knowledge-file`

解析状态 `status`：`PENDING`（待解析）/ `PARSING`（解析中）/ `DONE`（已完成）/ `FAILED`（失败）。
> 本模块只操作元数据记录；文件本身的物理上传/删除请使用「文件上传模块 `/api/file`」。

### 4.1 新增文档元数据记录

- **POST** `/api/knowledge-file`　（需鉴权）

请求体：

```json
{
  "fileName": "SpringBoot原理.md",
  "filePath": "2026/09/26/3f2c8a1b9d0e4f5a6b7c8d9e0f1a2b3c.pdf",
  "fileType": "md",
  "fileSize": 1024,
  "status": "PENDING",
  "category": "后端"
}
```

响应 `data`：

```json
{
  "id": 1,
  "fileName": "SpringBoot原理.md",
  "filePath": "2026/09/26/3f2c8a1b9d0e4f5a6b7c8d9e0f1a2b3c.pdf",
  "fileType": "md",
  "fileSize": 1024,
  "status": "PENDING",
  "chunkCount": 0,
  "errMsg": null,
  "category": "后端",
  "createTime": "2026-09-28T10:00:00",
  "updateTime": "2026-09-28T10:00:00"
}
```

### 4.2 更新解析状态

- **PUT** `/api/knowledge-file/{id}/status`　（需鉴权）
- 说明：解析流程回写状态，可同时回写分块数与失败原因。

请求体：

```json
{ "status": "DONE", "chunkCount": 12 }
```

或失败回写：

```json
{ "status": "FAILED", "errMsg": "PDF 解析超时" }
```

### 4.3 删除文档记录（含本地文件清理）

- **DELETE** `/api/knowledge-file/{id}`　（需鉴权）
- 说明：逻辑删除记录；若 `filePath` 指向 upload 目录下真实存在的文件，一并尽力删除物理文件。

### 4.4 查询文档详情

- **GET** `/api/knowledge-file/{id}`　（需鉴权）

### 4.5 分页查询文档

- **GET** `/api/knowledge-file`　（需鉴权）

Query 参数：`pageNum`、`pageSize`、`fileName`（文件名关键字）、`fileType`、`status`、`category`。

---

## 5. AI 会话模块（3 个接口）

Base Path：`/api/session`

### 5.1 创建会话

- **POST** `/api/session`　（需鉴权）

请求体：

```json
{ "title": "SpringBoot 配置问题" }
```

（`title` 可空，不传则由该会话首条提问自动截断生成。）

响应：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "id": 1,
    "title": "SpringBoot 配置问题",
    "createTime": "2026-09-28T10:00:00",
    "updateTime": "2026-09-28T10:00:00"
  }
}
```

### 5.2 分页查询会话列表

- **GET** `/api/session`　（需鉴权）

Query 参数：`pageNum`、`pageSize`、`title`（标题关键字，模糊匹配）。

### 5.3 删除会话

- **DELETE** `/api/session/{id}`　（需鉴权）
- 说明：逻辑删除会话，并级联逻辑删除该会话下的对话记录。

---

## 6. AI 对话记录模块（4 个接口）

Base Path：`/api/ai-chat-record`

对话类型 `chatType`：知识问答 / 复盘总结 / 日志生成 / 代码分析 / 接口文档（阶段三意图路由）。

### 6.1 新增对话记录

- **POST** `/api/ai-chat-record`　（需鉴权）

请求体：

```json
{
  "sessionId": 1,
  "query": "如何配置 SpringBoot 多数据源？",
  "answer": "配置多数据源需要...",
  "chatType": "知识问答",
  "docId": 3,
  "traceId": "trace_abc123",
  "traceInfo": "{\"retrieval_ms\":12,\"llm_ms\":340}"
}
```

（`answer`、`docId`、`traceId`、`traceInfo` 可空；会话标题为空时取首条 query 截断填充。）

### 6.2 删除对话记录

- **DELETE** `/api/ai-chat-record/{id}`　（需鉴权）

### 6.3 分页查询对话历史

- **GET** `/api/ai-chat-record`　（需鉴权）

Query 参数：`pageNum`、`pageSize`、`sessionId`、`chatType`。

### 6.4 按会话查询对话列表

- **GET** `/api/ai-chat-record/session/{sessionId}`　（需鉴权）
- 说明：按时间正序还原完整对话顺序，返回 `data` 为 `AiChatRecordVO[]` 列表。

---

## 7. 文件上传模块（2 个接口）

Base Path：`/api/file`

### 7.1 上传文件

- **POST** `/api/file/upload`　（需鉴权，`multipart/form-data`）
- 说明：支持 `pdf`/`docx`/`md`/`txt`，单文件上限 10MB；按日期分目录 + UUID 重命名存储，上传成功后自动在 `knowledge_file` 表插入记录（状态 `PENDING`）。

表单参数：

| 参数 | 类型 | 说明 |
|------|------|------|
| file | file | 上传的文件（必填，pdf/docx/md/txt） |
| category | string | 元数据过滤分类（可空） |

响应 `data`（同知识库文档 VO）：

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "id": 5,
    "fileName": "SpringBoot原理.md",
    "filePath": "2026/09/28/3f2c8a1b9d0e4f5a6b7c8d9e0f1a2b3c.md",
    "fileType": "md",
    "fileSize": 1024,
    "status": "PENDING",
    "chunkCount": 0,
    "errMsg": null,
    "category": "后端",
    "createTime": "2026-09-28T10:00:00",
    "updateTime": "2026-09-28T10:00:00"
  }
}
```

### 7.2 删除文件

- **DELETE** `/api/file/{id}`　（需鉴权）
- 说明：删除本地文件并逻辑删除数据库记录（文件删除的标准入口；知识库模块删除也会同步清理本地文件）。

---

## 8. AI 网关模块（阶段四新增，5 个接口）

Base Path：`/api/ai`

AI 网关是 Java 侧对 Python AI 微服务的统一转发入口。Java 只做字段收敛转发、SSE 透传、traceId 传递与对话落库，不实现任何 RAG / 向量检索 / LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）。所有 AI 请求都会由 Java 从 JWT 解析当前 `userId` 并注入转发请求，Python 侧据此做向量库 userId 隔离（日志库/文档库只检索当前用户数据，报错库全局共享）。

统一入口 `/api/ai/chat` 与 `/api/ai/chat/stream` 按 `chatType` 路由到 5 条链路；不传 `chatType` 时由 Python 侧 LLM 意图分类。5 条链路：`knowledge_qa`（知识问答）/ `summary`（复盘总结）/ `log_generate`（日志生成）/ `code_analysis`（代码分析）/ `api_doc`（接口文档）。

### 8.1 AI 统一对话入口（同步）

- **POST** `/api/ai/chat`　（需鉴权）
- 说明：字段收敛后转发 Python `POST /api/ai/chat`，返回归一化结果。生成唯一 traceId 贯穿全链路；携带 `sessionId` 时旁路落库 `ai_chat_record`（含 traceInfo）。`query/code/description` 三选一收敛到 `query`（`query` 优先，其次 `code`，最后 `description`）。

请求体：

```json
{
  "chatType": "knowledge_qa",
  "query": "SpringBoot 多数据源怎么配置",
  "code": null,
  "description": null,
  "sessionId": 1,
  "period": "week",
  "focus": null,
  "tags": ["java"],
  "logType": null,
  "category": "后端",
  "startTime": null,
  "endTime": null
}
```

响应 `data`：

```json
{
  "chat_type": "knowledge_qa",
  "content": "根据你的知识库，多数据源配置需要…… [1]",
  "citations": [ { "id": "file-5-chunk0", "content": "……", "score": 0.92, "source": "vector+bm25", "metadata": {} } ],
  "meta": {},
  "related_errors": []
}
```

### 8.2 AI 统一对话入口（SSE 流式）

- **POST** `/api/ai/chat/stream`　（需鉴权，`text/event-stream`）
- 说明：请求体同 `/api/ai/chat`。逐块透传 SSE 事件（`meta`/`related_errors`/`citations` → 若干 `delta` → `trace` → `done`，异常时 `error`），不先聚合；流正常结束后把完整 answer 落库 `ai_chat_record`（需携带 `sessionId`）。中途断开自动取消上游流。

### 8.3 代码分析确认归档

- **POST** `/api/ai/code-analysis/archive`　（需鉴权）
- 说明：转发 Python `POST /api/ai/code-analysis/archive`，按 error_type 归并、count 累加（用户确认分析正确后调用）。

请求体：

```json
{
  "code": "java.lang.NullPointerException\n    at com.demo.UserService.login(UserService.java:42)",
  "errorType": "NullPointerException",
  "fingerprint": "空指针：对象未判空",
  "rootCause": "对象为 null 时未判空",
  "solution": "调用前判空"
}
```

响应 `data`：`{ "fingerprint": "...", "error_type": "...", "count": 3, "root_cause": "...", "solution": "..." }`

### 8.4 代码分析高频统计

- **GET** `/api/ai/code-analysis/stats`　（需鉴权）
- 说明：转发 Python `GET /api/ai/code-analysis/stats`，按异常类型聚合出现次数。

响应 `data`：

```json
[
  { "error_type": "NullPointerException", "count": 3 },
  { "error_type": "超时", "count": 1 }
]
```

### 8.5 重建知识库索引（自愈入口）

- **POST** `/api/ai/rebuild/{sourceType}`　（需鉴权）
- 说明：清空并全量重放「当前用户」的对应知识库，修复 AI 服务不可用期间的漏增/漏改/漏删。`sourceType` ∈ `log`（日志库）/ `file`（文档库）。当前用户由 JWT 自动解析，只处理该用户数据、不触碰他人数据。同步执行，返回清空分块数、尝试重放条数与成功重放条数。
- 触发流程：Java 先调 Python 清空接口（带 `user_id`），再遍历业务库（`dev_log` 或 `knowledge_file`）中当前用户的记录逐条调 `ingest-log` / `ingest-file` 重放。

路径参数：

| 参数 | 类型 | 说明 |
|------|------|------|
| sourceType | string | `log` 重建日志库 / `file` 重建文档库 |

响应 `data`：

```json
{
  "sourceType": "log",
  "deletedCount": 20,
  "attemptedCount": 35,
  "succeededCount": 33
}
```

---

## 9. 接口汇总表

| # | 模块 | 方法 | 路径 | 鉴权 | 说明 |
|---|------|------|------|------|------|
| 1 | 用户 | POST | /api/user/register | 否 | 用户注册 |
| 2 | 用户 | POST | /api/user/login | 否 | 用户登录，返回 token |
| 3 | 用户 | GET | /api/user/info | 是 | 当前登录用户信息 |
| 4 | 日志 | POST | /api/dev-log | 是 | 新增日志（可关联标签） |
| 5 | 日志 | PUT | /api/dev-log/{id} | 是 | 修改日志 |
| 6 | 日志 | DELETE | /api/dev-log/{id} | 是 | 删除日志 |
| 7 | 日志 | GET | /api/dev-log/{id} | 是 | 日志详情 |
| 8 | 日志 | GET | /api/dev-log | 是 | 分页查询日志 |
| 9 | 标签 | POST | /api/tag | 是 | 新增标签 |
| 10 | 标签 | PUT | /api/tag/{id} | 是 | 修改标签 |
| 11 | 标签 | DELETE | /api/tag/{id} | 是 | 删除标签 |
| 12 | 标签 | GET | /api/tag/{id} | 是 | 标签详情 |
| 13 | 标签 | GET | /api/tag | 是 | 分页查询标签 |
| 14 | 文档 | POST | /api/knowledge-file | 是 | 新增文档元数据 |
| 15 | 文档 | PUT | /api/knowledge-file/{id}/status | 是 | 更新解析状态 |
| 16 | 文档 | DELETE | /api/knowledge-file/{id} | 是 | 删除文档记录 |
| 17 | 文档 | GET | /api/knowledge-file/{id} | 是 | 文档详情 |
| 18 | 文档 | GET | /api/knowledge-file | 是 | 分页查询文档 |
| 19 | 会话 | POST | /api/session | 是 | 创建会话 |
| 20 | 会话 | GET | /api/session | 是 | 分页查询会话 |
| 21 | 会话 | DELETE | /api/session/{id} | 是 | 删除会话 |
| 22 | 对话 | POST | /api/ai-chat-record | 是 | 新增对话记录 |
| 23 | 对话 | DELETE | /api/ai-chat-record/{id} | 是 | 删除对话记录 |
| 24 | 对话 | GET | /api/ai-chat-record | 是 | 分页查询对话历史 |
| 25 | 对话 | GET | /api/ai-chat-record/session/{sessionId} | 是 | 按会话查对话列表 |
| 26 | 文件 | POST | /api/file/upload | 是 | 上传文件 |
| 27 | 文件 | DELETE | /api/file/{id} | 是 | 删除文件 |
| 28 | AI 网关 | POST | /api/ai/chat | 是 | AI 统一对话入口（同步） |
| 29 | AI 网关 | POST | /api/ai/chat/stream | 是 | AI 统一对话入口（SSE 流式） |
| 30 | AI 网关 | POST | /api/ai/code-analysis/archive | 是 | 代码分析确认归档 |
| 31 | AI 网关 | GET | /api/ai/code-analysis/stats | 是 | 代码分析高频统计 |
| 32 | AI 网关 | POST | /api/ai/rebuild/{sourceType} | 是 | 重建知识库索引 |

> 共计 32 个接口：用户 3、日志 5、标签 5、文档 5、会话 3、对话 4、文件 2、AI 网关 5。
