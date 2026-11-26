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
