import request from './request'
import type { PageResult, Tag } from '@/types'

// 标签模块接口（对应 backend-java Base Path：/api/tag）

/** 分页查询参数：与后端 TagQueryDTO 对齐 */
export interface TagQueryParams {
  pageNum?: number
  pageSize?: number
  name?: string
}

/** 分页查询标签（name 为模糊匹配，可空） */
export function pageTag(params: TagQueryParams): Promise<PageResult<Tag>> {
  return request.get<PageResult<Tag>>('/tag', { params })
}

/** 新增/编辑标签请求体：与后端 TagSaveDTO 对齐 */
export interface TagSavePayload {
  name: string
}

/** 新增标签 */
export function createTag(data: TagSavePayload): Promise<Tag> {
  return request.post<Tag>('/tag', data)
}

/** 修改标签 */
export function updateTag(id: number, data: TagSavePayload): Promise<Tag> {
  return request.put<Tag>(`/tag/${id}`, data)
}

/** 删除标签（逻辑删除，同步解除与所有日志的关联） */
export function deleteTag(id: number): Promise<null> {
  return request.delete<null>(`/tag/${id}`)
}
