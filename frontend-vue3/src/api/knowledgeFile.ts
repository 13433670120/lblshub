import request from './request'
import type { KnowledgeFile, PageResult } from '@/types'

// 知识库文档模块接口（对应 backend-java：/api/knowledge-file 与文件上传 /api/file）

/** 分页查询参数：与后端 KnowledgeFileQueryDTO 对齐 */
export interface KnowledgeFileQueryParams {
  pageNum?: number
  pageSize?: number
  fileName?: string
  fileType?: string
  status?: string
  category?: string
}

/** 分页查询知识库文档 */
export function pageKnowledgeFile(params: KnowledgeFileQueryParams): Promise<PageResult<KnowledgeFile>> {
  return request.get<PageResult<KnowledgeFile>>('/knowledge-file', { params })
}

/** 删除文档（逻辑删除，同步尽力清理本地文件） */
export function deleteKnowledgeFile(id: number): Promise<null> {
  return request.delete<null>(`/knowledge-file/${id}`)
}

/** 上传文件（multipart/form-data，category 可选；上传成功后后端自动落库并异步解析） */
export function uploadKnowledgeFile(file: File, category?: string): Promise<KnowledgeFile> {
  const formData = new FormData()
  formData.append('file', file)
  if (category) formData.append('category', category)
  // 文件上传可能较慢，单独放宽超时；axios 会自动为 FormData 设置 multipart 边界
  return request.post<KnowledgeFile>('/file/upload', formData, { timeout: 60000 })
}
