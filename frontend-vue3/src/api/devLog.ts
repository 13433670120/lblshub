import request from './request'
import type { DevLog, PageResult } from '@/types'

// 开发日志模块接口（对应 backend-java Base Path：/api/dev-log）

/** 分页查询参数：与后端 DevLogQueryDTO 对齐（type / tagId / startTime / endTime） */
export interface DevLogQueryParams {
  pageNum?: number
  pageSize?: number
  type?: string
  tagId?: number
  startTime?: string
  endTime?: string
}

/** 新增/编辑请求体：与后端 DevLogSaveDTO 对齐 */
export interface DevLogSavePayload {
  title: string
  content: string
  type: string
  status?: string
  tagIds?: number[]
}

/** 分页查询日志 */
export function pageDevLog(params: DevLogQueryParams): Promise<PageResult<DevLog>> {
  return request.get<PageResult<DevLog>>('/dev-log', { params })
}

/** 查询日志详情（含标签列表） */
export function getDevLog(id: number): Promise<DevLog> {
  return request.get<DevLog>(`/dev-log/${id}`)
}

/** 新增日志 */
export function createDevLog(data: DevLogSavePayload): Promise<DevLog> {
  return request.post<DevLog>('/dev-log', data)
}

/** 修改日志 */
export function updateDevLog(id: number, data: DevLogSavePayload): Promise<DevLog> {
  return request.put<DevLog>(`/dev-log/${id}`, data)
}

/** 删除日志（逻辑删除） */
export function deleteDevLog(id: number): Promise<null> {
  return request.delete<null>(`/dev-log/${id}`)
}
