// 前端全局共享类型定义
// 与 backend-java 的 Result<T> / 各 VO 结构一一对应，字段名保持一致

/** 后端统一返回体 Result<T>（HTTP 200 时响应拦截器会解包出其中的 data；删除等接口 data 为 null，故标记可空） */
export interface Result<T = unknown> {
  code: number
  message: string
  data: T | null
}

/** 用户信息（注册 / 登录 / 获取当前用户 共用结构，不含密码） */
export interface UserInfo {
  id: number
  username: string
  nickname: string
  email: string | null
  role: string
  createTime: string
}

/** 登录成功返回：JWT token + 用户信息 */
export interface LoginResult {
  token: string
  user: UserInfo
}

/** 分页返回体 PageResult<T> */
export interface PageResult<T> {
  records: T[]
  total: number
  pageNum: number
  pageSize: number
  pages: number
}

/** 标签（纯标签表，「分类」由 dev_log.type 承担） */
export interface Tag {
  id: number
  name: string
  createTime: string
}

/** 日志类型：学习 / 开发 / 问题 */
export type LogType = '学习' | '开发' | '问题'

/** 发布状态：DRAFT 草稿 / PUBLISHED 已发布 */
export type LogStatus = 'DRAFT' | 'PUBLISHED'

/** 开发日志（含关联标签列表） */
export interface DevLog {
  id: number
  title: string
  content: string
  type: LogType
  status: LogStatus
  createTime: string
  updateTime: string
  tags: Tag[]
}

/** 文档解析状态：PENDING 待解析 / PARSING 解析中 / DONE 已完成 / FAILED 失败 */
export type FileStatus = 'PENDING' | 'PARSING' | 'DONE' | 'FAILED'

/** 知识库文档（文件上传后自动落库，含解析状态/分块数/分类等元数据） */
export interface KnowledgeFile {
  id: number
  fileName: string
  filePath: string | null
  fileType: string
  fileSize: number
  status: FileStatus
  chunkCount: number
  errMsg: string | null
  category: string | null
  createTime: string
  updateTime: string
}

/** AI 会话（对话历史按会话聚合） */
export interface Session {
  id: number
  title: string | null
  createTime: string
  updateTime: string
}

/** AI 对话记录（含 traceId + 可观测字段） */
export interface AiChatRecord {
  id: number
  sessionId: number
  query: string
  answer: string | null
  chatType: string | null
  docId: number | null
  traceId: string | null
  traceInfo: string | null
  createTime: string
  updateTime: string
}

/** AI 链路类型（Java 网关英文枚举，与 Python chat_type 一致） */
export type ChatType = 'knowledge_qa' | 'summary' | 'log_generate' | 'code_analysis' | 'api_doc'

/** 引用溯源（检索类回答的 citation） */
export interface Citation {
  id: string
  content: string
  score: number | null
  source: string
  metadata: Record<string, unknown>
}

/** SSE trace 事件：全链路可观测（耗时 / token 用量 / 各阶段） */
export interface TraceInfo {
  trace_id?: string
  chat_type?: string
  duration_ms?: number
  tokens?: { prompt?: number; completion?: number; total?: number }
  stages?: Array<{ name?: string; duration_ms?: number; recall_count?: number; model?: string }>
}
