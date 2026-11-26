# 阶段五：前端页面开发（Vue3 + TypeScript + Element Plus）

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段五开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 每轮开发前，先查看 [待办清单.md](../待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段四已完成：Java AI 网关接口（含 SSE 流式 + traceId 落库）可用
- 阶段二 27 个 CRUD 接口可用（前端传统页面的主要数据源，见 `docs/Java后端接口清单.md`）
- 前端脚手架已就绪：vite + vue3 + ts + element-plus + pinia + axios 已安装（缺 vue-router，第 1 轮补）

## 阶段五总目标

只操作 frontend-vue3 模块，完成完整前端页面：登录鉴权 + 传统 CRUD 页面（日志/标签/知识库/会话）+ AI 对话界面（SSE 流式）+ AI 工具页（生成类 + 复盘总结）。

最终输出：一个可交互、可演示、能写进简历的完整前端，与后端（阶段二/四接口）全量打通。

## 技术要点（面试可讲点）

- SSE 流式对话：`fetch` 流式读取（POST 接口，EventSource 仅支持 GET，不可用），逐字渲染 AI 回复
- 代码高亮 + Markdown 渲染：AI 回复里的代码块高亮、表格/列表正确渲染；渲染前 DOMPurify 消毒防 XSS
- 路由守卫 + token 持久化：未登录跳登录，刷新不丢登录态
- Axios 拦截器：统一注入 token、统一解包返回体、统一错误提示

## 开发顺序

工程底座（路由/Pinia/Axios/布局/登录）→ 日志 + 标签 → 知识库文档 → AI 对话（SSE）→ AI 生成类 + 收尾

## 联调字段与协议约定（第 4/5 轮 AI 页面必读）

- **请求体走 Java 网关 DTO，字段是 camelCase**：`chatType` / `logType` / `sessionId` / `startTime` / `endTime` / `category` / `period` / `focus` / `tags`
- **同步响应 `data` 是 snake_case**：`chat_type` / `content` / `citations` / `meta` / `related_errors`（`citations` 元素 `{id, content, score, source, metadata}`；`meta` 代码分析时含 `error_type/fingerprint/root_cause/solution`，复盘时含 `period/start_time/end_time/focus`）
- **流式接口为 `POST /api/ai/chat/stream`**，返回 `text/event-stream`，事件顺序：`meta` / `related_errors` / `citations`（非 delta 事件先到，需先存下来）→ 若干 `delta`（`{content}` 增量）→ `trace` → `done`，异常时 `error`。EventSource 仅支持 GET，不能用；须用 fetch 流式读取 + 手动解析 SSE 行。
- AI 回复经 Markdown 渲染后输出为 HTML，渲染前必须 DOMPurify 消毒（防 AI 输出注入脚本）。
- 生成类/检索类复用统一入口 `/api/ai/chat`（同步）与 `/api/ai/chat/stream`（流式），用 `chatType` 区分，不另造接口。

---

## 第1轮：工程底座 + 登录

任务：搭好前端工程底座（路由、状态、请求封装、布局），完成登录注册，为所有页面打底。

需要完成：

1. 安装并配置 Vue Router：登录页 + 主布局（侧边栏导航 + 顶栏用户信息）
2. Pinia 用户 store：token、用户信息、登录/登出 action
3. 完善 Axios 封装（已有 `src/api/request.ts` 骨架）：请求拦截注入 token、响应拦截统一解包 Result、401 跳登录、错误 ElMessage 提示
4. 路由守卫：未登录跳登录页，已登录进主布局
5. 登录 / 注册页（表单校验 + 登录态写入）
6. 主布局：侧边栏菜单（日志、标签、知识库、AI 对话、AI 工具）+ 顶栏（用户昵称、退出登录）
7. package.json 补充：vue-router

要求：

- token 存 localStorage，刷新不丢登录态
- 401 自动跳登录并提示，错误统一 ElMessage
- 遵循 CLAUDE.md 前端规范（TS、组件化）

验证：

- 登录成功进主布局，token 持久化，退出清除
- 未登录访问受保护路由自动跳登录
- 后端接口返回 401 时自动跳登录

---

## 第2轮：日志模块（时间线 + CRUD + 筛选）

任务：完成日志核心页面——列表（时间线/表格）、新增/编辑、详情、删除、筛选。

需要完成：

1. 日志列表页：分页表格 + 时间线视图，支持类型 / 标签 / 时间范围筛选
2. 日志新增/编辑：标题、类型（学习/开发/问题）、内容、标签多选、发布状态（草稿/已发布）
3. 日志详情：完整内容 + 标签展示（正文 Markdown 渲染）
4. 删除：确认弹窗 + 逻辑删除
5. 时间线展示（特色）：按日期分组的时间线视图，只展示已发布（PUBLISHED）日志，突出「开发日志」产品感

要求：

- 分页、筛选字段与后端接口对齐（type / tagId / startTime / endTime）
- 内容编辑先走「textarea 输入 + Markdown 实时预览」轻量方案，暂不引入重富文本编辑器（遵守最小可用优先）
- 正文展示用 Markdown 渲染（复用第 4 轮的渲染组件），保证 AI 回填的 markdown 日志能正确显示、不露 `##` 语法
- 时间线只展示已发布（PUBLISHED）；草稿仅在表格视图可见并打「草稿」标记（后端列表接口不按 status 过滤，前端自行按 status 区分视图）
- 时间线视图按日期分组与「每页 10 条」分页会冲突（一天可能跨页切断）：时间线用较大 pageSize 或「加载更多」，表格视图才用分页
- 标签多选走 `el-select` 的 remote 搜索（标签接口分页，按 name 模糊查），不一次性全量拉
- 筛选/搜索加 debounce，列表有 loading 与 empty 状态

验证：

- 新增/编辑/删除/查询走通，筛选生效
- 时间线视图正常按日期分组
- 换账号看不到他人数据（后端已隔离，前端只做展示）

---

## 第3轮：标签管理 + 知识库文档

任务：完成标签管理和知识库文档两个轻量模块页面。

需要完成：

1. 标签管理页：列表、新增、编辑、删除
2. 知识库文档页：文件上传（el-upload）、文档列表（文件名/类型/大小/解析状态/分块数/分类）、删除
3. 解析状态展示：PENDING/PARSING/DONE/FAILED 用不同颜色标签展示，FAILED 展示 errMsg
4. 解析状态刷新：上传后手动刷新或轮询，查看解析进度（阶段四解析是异步的）

要求：

- 文件上传类型/大小校验与后端一致（pdf/docx/md/txt，10MB 内）
- 分类字段在上传时设定、之后只读：后端无「更新 category」接口，且 category 已烧入向量 metadata，改库不改向量库会导致知识问答按 category 过滤不一致
- `el-upload` 默认 action 走组件自身 XHR、不经过 axios 拦截器，必须显式带 token（`:headers` 注入 `Authorization: Bearer <token>`，或用 `:http-request` 走封装的 axios），否则上传 401
- 解析状态轮询只针对 PENDING/PARSING 的条目，DONE/FAILED 即停，避免无限轮询

验证：

- 标签 CRUD 走通
- 上传文件 → 列表出现 → 解析状态从 PENDING 变 DONE/FAILED 可看到

---

## 第4轮：AI 对话界面（SSE 流式，核心亮点）

任务：完成 AI 对话界面——会话列表 + 流式对话 + 代码高亮 + Markdown 渲染 + 引用溯源。这是前端最值钱的页面。

需要完成：

1. 会话列表页：左侧会话列表（新建、切换、删除）；新建会话先 `POST /api/session`（标题可空）拿 sessionId，发送首条消息后由后端按 query 截断填充标题，前端需重新拉会话列表刷新标题
2. 对话界面：消息列表（用户/AI 气泡）+ 输入框 + 发送 + 「停止生成」按钮（AbortController 中止流）；顶部放可选「分类」下拉（category 过滤，默认不选=全量检索）
3. SSE 流式接收：fetch 流式读取并手动解析 SSE 行（事件协议见「联调字段与协议约定」），逐字/逐块渲染；非 delta 事件（meta/related_errors/citations/trace）先存下来，delta 追加进当前消息
4. Markdown 渲染 + 代码高亮：AI 回复用 Markdown 渲染（marked/markdown-it），渲染前 DOMPurify 消毒，代码块高亮 + 复制按钮
5. 引用溯源展示：检索类回答内联展开引用（citation 的 content + score + source），不做跳转（citation.id 是 chunk id、无对应文档详情页）
6. 对话历史加载：切换会话按时间正序加载历史（`GET /api/ai-chat-record/session/{sessionId}`）
7. package.json 补充：marked（或 markdown-it）、highlight.js（或 shiki）、dompurify

要求：

- 流式体验顺滑，逐字/逐块渲染，不整段卡顿；渲染过程中自动滚动到底部
- 对话页主链路为 knowledge_qa（显式传 chatType=knowledge_qa，可选 category 过滤）；生成/复盘/分析等非对话型链路归第 5 轮 AI 工具页
- Markdown 表格/列表/代码块渲染正确，代码可一键复制；渲染前 DOMPurify 消毒防 XSS
- 会话新建/切换/删除走通，历史正确加载；新建会话标题由后端首条 query 填充，前端重拉列表刷新
- AI 服务超时/降级返回兜底提示时，前端友好展示（不渲染成报错）
- AI 回复气泡下方用小字展示本次耗时 + token 用量（默认折叠一行，点击展开 traceId），数据取自 SSE `trace` 事件，体现全链路可观测亮点

验证：

- 发送问题，AI 逐字流式回复
- 代码块高亮、Markdown 正常渲染
- 检索类问题内联展示引用来源
- 切换会话加载对应历史
- 点「停止生成」能中止流式输出
- AI 气泡下方能看到耗时/token（trace 事件已解析）

---

## 第5轮：AI 工具页（日志生成 / 代码分析 / 接口文档 / 复盘总结）+ 收尾

任务：完成 AI 工具页的四个功能 tab（日志生成、代码分析、接口文档、复盘总结），并做整体收尾。

需要完成：

1. AI 日志生成页：输入工作描述 → 生成结构化日志（一键回填到日志新增表单；生成物为 markdown，只回填 content，title/type 仍需手填）
2. AI 代码分析页：粘贴报错/代码 → 展示分析结果（原因/定位/方案/规避）+ 历史同类报错 related_errors（含高频次数）+ 「确认归档」按钮（调 /archive，入参 error_type/fingerprint/root_cause/solution 取自 meta/SSE meta 事件）+ 高频统计 stats
3. AI 接口文档生成页：粘贴接口代码/描述 → 展示生成的标准接口文档
4. 复盘总结入口：并入「AI 工具」页作为一个 tab（period/focus/logType 表单），与生成类三个 tab 并列，不单设页面
5. 收尾：全页面自测、体验打磨、README 补充前端启动说明

要求：

- AI 工具页用顶部 tab 页签组织四个功能：复盘总结 / 日志生成 / 代码分析 / 接口文档
- 生成类页面复用 AI 网关接口（chatType 区分），不另造接口；字段名遵循「联调字段与协议约定」（请求 camelCase、响应 snake_case）
- 日志生成结果可一键回填到日志表单（回填 content），体现「AI 赋能业务」闭环
- 日志生成 / 接口文档用同步 `/api/ai/chat`（需完整结果回填/复制）；代码分析用流式 `/api/ai/chat/stream`（分析较慢，流式体验好）

验证：

- 三类生成功能各测一遍，结果正确展示；代码分析「确认归档」后 stats 次数 +1
- 复盘总结在 AI 工具页按 week/month 触发，结果正确展示
- 日志生成一键回填到日志表单（content 已填充）
- 全站页面走通无报错，前后端数据一致

---

## 阶段五完成标志

- 登录鉴权 + 路由守卫 + token 持久化
- 日志/标签/知识库完整 CRUD 页面 + 筛选 + 时间线
- AI 对话界面 SSE 流式 + 代码高亮 + 引用溯源
- AI 工具页（日志生成 / 代码分析 / 接口文档 / 复盘总结）可用，日志生成可回填
- 全站可交互、可演示，与后端接口全量打通

完成后进入后续阶段：项目优化与文档完善（README、体验打磨等）；其中 Docker 容器化部署单独列为阶段六（见 stage-6.md）。
