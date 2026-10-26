# Python AI 服务接口清单（阶段三第 4A / 4B 轮）

> 阶段三第 4A 轮交付物：5 条 AI 功能链路的 REST 接口 + SSE 流式端点，供阶段四 Java WebClient 调用。
> 阶段三第 4B 轮新增：LangGraph 意图路由统一入口 `/api/ai/chat`。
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
| `done` | `{"status": "ok"}` | 正常结束 |
| `error` | `{"message": "错误信息"}` | 流式过程中出错 |

---

## 1. 知识库问答（检索类）

`POST /api/ai/knowledge-qa`

**请求**

```json
{
  "query": "Java Stream 流式编程怎么用",
  "tags": ["java"],
  "log_type": "学习",
  "start_time": 1750000000,
  "end_time": 1760000000
}
```

（`tags` / `log_type` / `start_time` / `end_time` 均可选，用于元数据过滤）

**响应**

```json
{
  "code": 200,
  "message": "操作成功",
  "data": {
    "answer": "根据你的知识库，Java Stream 用于对集合做链式处理…… [1]",
    "citations": [
      {
        "id": "log-java-stream-chunk0",
        "content": "今天学习了 Java 8 的 Stream 流式编程……",
        "score": 0.92,
        "source": "vector+bm25",
        "metadata": { "tag": "java", "log_type": "学习", "timestamp": 1750000000 }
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
{ "period": "week", "focus": "Java", "tags": null, "log_type": null }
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
  "query": "Java Stream 流式编程怎么用",
  "period": "week",
  "focus": null,
  "tags": ["java"],
  "log_type": null,
  "start_time": null,
  "end_time": null
}
```

- `chat_type`：`knowledge_qa` / `summary` / `log_generate` / `code_analysis` / `api_doc`，或 `null`（走意图分类）
- `query`：统一主输入（问答问题 / 工作描述 / 报错文本 / 接口代码）；`summary` 可留空（走 `focus` / 默认查询词）
- 其余字段（`period` / `focus` / `tags` / `log_type` / `start_time` / `end_time`）为某几条链路专用，其余链路忽略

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

