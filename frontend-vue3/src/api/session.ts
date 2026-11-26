import request from './request'
import type { PageResult, Session } from '@/types'

// AI 会话模块接口（对应 backend-java：/api/session）

/** 分页查询参数：与后端 SessionQueryDTO 对齐 */
export interface SessionQueryParams {
  pageNum?: number
  pageSize?: number
  title?: string
}

/** 创建会话（title 可空，不传由首条提问自动截断生成） */
export function createSession(data: { title?: string } = {}): Promise<Session> {
  return request.post<Session>('/session', data)
}

/** 分页查询会话列表（后端按 updateTime 倒序，最近更新的会话在前） */
export function pageSession(params: SessionQueryParams): Promise<PageResult<Session>> {
  return request.get<PageResult<Session>>('/session', { params })
}

/** 删除会话（逻辑删除，并级联删除其下对话记录） */
export function deleteSession(id: number): Promise<null> {
  return request.delete<null>(`/session/${id}`)
}
