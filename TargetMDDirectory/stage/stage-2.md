# 阶段二：Java 后端业务 CRUD 开发

## 开发依据与工作规则

**本次开发的两份依据文档：**

1. `CLAUDE.md`（优先级最高）：项目全局架构、技术栈、编码规范，所有代码输出必须遵守。
2. 本文件（阶段二开发计划）：当前阶段规划，定义任务范围、模块需求与验收标准。

**工作规则：**

- 每轮开发前，先查看 [待办清单.md](../待办清单.md)，确认是否有上一轮遗留的待办环节需在本轮或后续轮次补上。
- 所有代码、设计、修改，必须同时参考这两份文档，缺一不可。
- 不实现本阶段规划以外的功能，不擅自做全局重构。
- 每次给出方案前，先简要核对：① 是否符合 CLAUDE.md 规范；② 是否满足本阶段要求。
- 需求与 CLAUDE.md 冲突时，主动指出矛盾点，交用户决策，不自作主张。

## 前置确认（开始前必须满足）

- 阶段一已完成：三套脚手架均可独立启动，根目录 CLAUDE.md 已就位
- PostgreSQL 本地已启动，已创建数据库 `dev_log`（application-dev.yml 已配置）
- 已提交干净的脚手架版本（git 工作区干净）

## 阶段二总目标

只操作 backend-java 模块，完成传统业务 CRUD 全链路，不涉及 Python AI 服务、不做前端对接。
最终输出：完整用户鉴权 + 核心业务表 CRUD + 文件上传 + 统一工程规范，全部接口可通过 Postman 独立测试。

## 开发顺序

基础工程底座 → 用户鉴权模块 → Knife4j 接口文档 → 核心业务 CRUD（日志/标签 → 文档/会话/对话记录）→ 文件上传 → 收尾全量验证

---

## 第1轮：基础工程底座

任务：先搭好工程化公共底座，再写业务代码，避免后续边写业务边改基础配置。只操作 backend-java，不写业务 Controller。

需要完成：

1. 统一返回体 `Result<T>`：code / message / data，提供成功、失败静态方法
2. 状态码枚举 `ResultCode`：SUCCESS、PARAM_ERROR、UNAUTHORIZED、FORBIDDEN、NOT_FOUND、SERVER_ERROR
3. 业务异常 `BusinessException`：继承 RuntimeException，携带 code
4. 全局异常处理器 `GlobalExceptionHandler`：捕获业务异常、参数校验异常、兜底 Exception，统一返回 Result
5. MyBatis-Plus 配置：分页插件、主键自增、自动填充（createTime / updateTime）、逻辑删除
6. 基础实体基类 `BaseEntity`：id、createTime、updateTime、deleted
7. 完善 application-dev.yml：PostgreSQL 连接占位、JWT 占位、MyBatis-Plus 配置
8. pom.xml 补充 `spring-boot-starter-validation`（参数校验依赖）

要求：

- 严格分层：controller / service / mapper / entity / config / common / exception
- 配置类放 config 包，通用工具放 common 包
- 不新增任何业务表和业务 Controller

验证：

- 启动 SpringBoot，确认无报错
- 临时访问验证接口（/hello 返回统一成功 Result；/error-demo 抛业务异常验证全局处理）

---

## 第2轮：用户模块 + SpringSecurity + JWT 鉴权

任务：完成用户注册、登录、JWT 签发、接口鉴权拦截，是所有业务的权限基础。

需要完成：

1. 用户实体 User：继承 BaseEntity，字段 username、password、nickname、email、role
2. UserMapper 接口：继承 BaseMapper
3. UserService 接口与实现：注册、登录、根据用户名查询
4. 密码加密：BCryptPasswordEncoder
5. JWT 工具类：生成 token、解析 token、校验有效性
6. SpringSecurity 配置：放行登录/注册接口，其余需 token；添加 JWT 认证过滤器
7. UserController：
   - POST /api/user/register 注册
   - POST /api/user/login 登录，返回 token 和用户信息
   - GET /api/user/info 获取当前登录用户信息

要求：

- 注册校验用户名唯一性，密码加密存储
- 登录失败返回明确错误信息
- 接口参数校验，统一返回 Result 格式

验证（用 Postman / Apifox 实测）：

- 注册：正常成功、重复用户名报错
- 登录：正确返回 token、错误密码提示失败
- 携带 token 访问 /api/user/info 正常返回；不带 token 被拦截

---

## 第3轮：Knife4j 接口文档集成

任务：此时 Security 配置已成型，集成 Knife4j 最顺，直接在配置里放行 doc 相关路径。

需要完成：

1. pom.xml 引入适配 SpringBoot3 的 `knife4j-openapi3-jakarta-spring-boot-starter`
2. Knife4j 配置类：项目基本信息、接口扫描包
3. SpringSecurity 配置放行所有 doc 相关静态资源与接口路径
4. 给第2轮已写的 UserController 接口补充 Swagger3 注解
5. 启动后访问 /doc.html 可正常打开接口文档

要求：

- 只做接口文档集成，不修改业务逻辑
- 需要鉴权的接口支持在页面上输入 token

验证：访问 http://localhost:8080/doc.html 正常打开，接口已收录。

---

## 第4轮：开发日志 + 标签 + 关联表（日志-标签多对多）

任务：完成开发日志与标签两个模块的完整 CRUD，以及二者之间的多对多关联。这是核心业务里耦合最紧的一组，需一起开发并一起验证标签筛选。

1. 开发日志模块 DevLog（表 dev_log）
   - 字段：title、content、type（学习/开发/问题）、status、userId
   - 标签通过中间表 dev_log_tag 关联，新增/编辑日志时同步维护关联记录
   - 接口：新增、修改、删除、按 id 查询、分页查询（按用户、类型、标签、时间范围筛选）

2. 标签模块 Tag（表 tag）
   - 字段：name、userId
   - 说明：tag 为纯标签表，「分类」由 dev_log.type 承担，勿混淆
   - 接口：新增、修改、删除、分页查询、按 id 查询

3. 日志-标签关联表 DevLogTag（表 dev_log_tag）
   - 字段：logId、tagId（logId + tagId 唯一约束）
   - 说明：多对多中间表，随日志新增/编辑由 DevLog 模块维护，不单独暴露 CRUD 接口

要求：

- 所有实体继承 BaseEntity
- 分页查询支持多条件筛选
- 数据权限：用户只能操作自己的数据，通过当前登录 userId 过滤
- Controller 层参数校验，所有接口需 token 鉴权
- 统一返回 Result 格式，添加 Swagger 注解

验证：

- DevLog、Tag 增删改查各测一遍
- 验证分页、条件筛选正常
- 日志新增/编辑后 dev_log_tag 关联正确，按标签筛选日志生效
- 换用户 token，查不到其他用户数据
- 无 token 访问被拦截

---

## 第5轮：知识库文档 + AI 会话 + AI 对话记录

任务：完成知识库文档、AI 会话、AI 对话记录三个模块的完整 CRUD，为阶段三 AI 服务与文件上传做准备。三个模块均为较简单的单表 CRUD。

1. 知识库文档模块 KnowledgeFile（表 knowledge_file）
   - 字段：fileName、filePath、fileType、fileSize、status（待解析/解析中/已完成/失败）、chunkCount（分块数）、errMsg（解析失败原因）、category（元数据过滤分类，可空）、userId
   - 接口：新增记录、修改状态、删除、分页查询、id 查询详情

2. AI 会话模块 Session（表 session）
   - 字段：title（会话标题，默认取首条 query 截断）、userId
   - 接口：创建会话、分页查询会话列表、删除会话

3. AI 对话记录模块 AiChatRecord（表 ai_chat_record）
   - 字段：sessionId（关联 session 表）、query、answer、chatType、docId、traceId（链路标识，阶段四落库）、traceInfo（JSON，存储查询/召回/重排/LLM 耗时与 token 用量，阶段四落库）、userId
   - 接口：新增记录、删除、分页查询历史、按会话 id 查询对话列表

要求：

- 所有实体继承 BaseEntity
- 分页查询支持多条件筛选
- 数据权限：用户只能操作自己的数据，通过当前登录 userId 过滤
- Controller 层参数校验，所有接口需 token 鉴权
- 统一返回 Result 格式，添加 Swagger 注解

验证：

- 三个模块增删改查各测一遍
- 验证分页、条件筛选正常
- 换用户 token，查不到其他用户数据
- 无 token 访问被拦截

---

## 第6轮：文件上传功能

任务：实现本地文件上传与管理，为后续 AI 解析文档做准备，暂不调用 Python AI 服务。

需要完成：

1. 文件上传配置：本地上传路径、文件大小限制、允许类型（pdf、docx、md、txt）
2. FileController：
   - POST /api/file/upload 上传文件（MultipartFile）
   - DELETE /api/file/{id} 删除文件
3. 上传成功后自动在 knowledge_file 表插入记录，状态为「待解析」
4. 文件按日期分目录存储，重命名避免重复
5. 校验文件大小、类型，非法文件返回错误提示

要求：

- 上传接口需 token 鉴权，关联当前登录用户
- 统一返回 Result，包含文件 id、文件名、存储路径
- 删除文件同时删除本地文件与数据库记录

验证：

- 上传合法文件成功、数据库生成记录
- 超大文件、非法类型报错正常
- 删除文件，本地与数据库同步删除

---

## 第7轮：阶段二收尾 & 全量接口验证

任务：查漏补缺，完善规范，输出接口文档，确保阶段二完整可用。

需要完成：

1. 检查所有接口 Swagger 注解完整性，确保 /doc.html 展示完整
2. 检查所有删除操作均为逻辑删除
3. 检查所有查询都做了用户数据权限过滤
4. 生成接口清单文档，输出到 docs/Java后端接口清单.md

验证：

- 全部接口走一遍 Postman，无报错、返回格式统一
- 访问接口文档页，确认所有接口已收录
- 查看数据库，确认表结构自动生成、字段正确

---

## 阶段二完成标志

- 用户注册登录、JWT 鉴权、权限拦截正常
- 5 个核心业务模块（日志/标签/文档/会话/对话记录）+ 日志-标签关联表 CRUD 完整可用
- 文件上传功能正常，关联数据库记录
- 统一返回、全局异常、Knife4j 接口文档齐全
- 所有接口可通过 Postman 独立测试
- 用户数据权限控制生效

完成后即可进入阶段三：Python AI 微服务开发。
