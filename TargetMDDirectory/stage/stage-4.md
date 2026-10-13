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

只操作 backend-java（联调中发现的问题可少量修正 ai-python-service），通过 WebClient 调用 Python AI 服务，打通「前端/外部 → Java → Python → 返回」完整链路，AI 对话数据真实落库 `ai_chat_record`。

最终输出：AI 网关接口 + SSE 流式透传 + traceId 全链路落库 + 降级兜底，整套链路可端到端跑通，为阶段五前端提供稳定接口。

## 关键原则（防返工）

- **接口以阶段三为准**：Python 侧 AI 接口的路径、请求/响应体以阶段三第 4 轮定义为唯一权威。本阶段只做「对接」，不另造一套接口规范；阶段三接口若有调整，本阶段随之对齐即可。
- **本阶段重心在 Java 侧**：WebClient 封装、SSE 透传、traceId 传递、落库、降级——这些不依赖 Python 接口细节，是联调的核心工程活。
- **Java 只转发与落库，不实现任何 RAG/LLM 逻辑**（遵守 CLAUDE.md 第 1、2 条）。

## 开发顺序

WebClient 底座 → AI 网关接口 + 文档解析触发 → SSE 流式透传 → traceId 落库 → 降级 + 全链路验证

---

## 第1轮：WebClient 响应式调用底座

任务：封装 WebClient 调用 AI 服务的公共能力，为后续各轮打底。

需要完成：

1. WebClient Bean 配置：连接池（Reactor Netty）、连接/读写超时、最大响应字节（避免 SSE 大响应被截断）
2. AI 服务配置项：`ai-service.base-url`（默认 `http://localhost:8000`）、超时时间全部外置到 application-dev.yml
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

## 第2轮：AI 网关接口 + 文档解析触发

任务：新增 Java AI 网关 Controller，对外暴露统一 AI 入口，内部转发 Python；打通「文档上传 → 解析 → 状态回写」闭环。

需要完成：

1. AI 网关 Controller：对外统一入口 `POST /api/ai/chat`（chatType 字段路由），接收 query/sessionId/chatType/参数 → WebClient 转 Python 对应接口 → 返回 Result
2. 对接 5 条链路：知识问答、复盘总结、日志生成、代码分析、接口文档（对应阶段三各功能接口，接口细节以阶段三为准）；并转发 code-analysis 检索化新增的 `POST /api/ai/code-analysis/archive`（确认归档）与 `GET /api/ai/code-analysis/stats`（高频统计）
3. 文档解析触发：文件上传后（阶段二已有上传接口）触发 Python 解析，解析结果回写 `knowledge_file` 的 status / chunkCount / errMsg
4. 处理待办清单 #4：解析时物理文件不存在 → 回写 `status=FAILED` + `errMsg`，不让解析链路抛异常崩掉

要求：

- Java 只做转发与落库，不实现任何 RAG / 向量检索 / LLM 解析逻辑（遵守 CLAUDE.md）
- AI 网关接口同样走 JWT 鉴权 + 用户数据权限隔离
- 生成接口同时输出请求/响应示例（遵守 CLAUDE.md 第 6 条）

验证：

- 5 类意图各调一遍，Java 转 Python 正常返回；code-analysis 的 /archive、/stats 转发正常
- 上传文件 → 触发解析 → 状态从 PENDING 变 DONE（或 FAILED）
- 文件缺失场景回写 FAILED + errMsg，服务不崩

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
2. 全链路端到端验证：登录 → 上传文档 → 触发解析 → AI 问答 → 流式 → 落库 → 查询对话历史，走通主流程
3. 接口清单补充：把 AI 网关接口补进 `docs/Java后端接口清单.md`

要求：

- 降级返回明确错误码 + 提示，前端（阶段五）可据此展示
- 主流程全链路无报错、数据正确、traceId 可追踪

验证：

- 停掉 Python 服务，调 AI 网关返回友好错误码
- 全链路走通一遍，数据完整落库，对话历史可查

---

## 阶段四完成标志

- Java 通过 WebClient 调用 Python 5 条链路全部可用（含 code-analysis 的 /archive、/stats）
- SSE 流式透传正常，逐字输出，流结束后落库
- traceId 贯穿全链路，`ai_chat_record` 落库完整（含 traceInfo）
- 文档上传 → 解析 → 状态回写闭环，文件缺失回写 FAILED
- Python 不可用/超时降级兜底，不抛 500

完成后即可进入阶段五：前端页面开发。
